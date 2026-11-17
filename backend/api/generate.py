import os
import glob
import hashlib
import io
import json
import math
import posixpath
import re
import yaml
import shutil
import stat
import tempfile
import uuid
import zipfile
from copy import deepcopy
from datetime import datetime as dt, timezone
from pathlib import PurePosixPath
from typing import List
from urllib.parse import quote, unquote
from fastapi import APIRouter, BackgroundTasks, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError
from wand.image import Image
from wand.exceptions import WandException
from schemas.generate import GenerateConfig, GenerateRequest, PackageExportRequest
from pydantic import BaseModel
from state.manager import task_manager
from services.generation_markers import generation_output_files
from omrexams.generate import Generate
from omrexams.profiles import question_rules, select_student_profiles, validate_profiles
from omrexams.configuration import (
    config_part_paths, configuration_files, load_config, resolve_config, save_config_directory,
)
from omrexams.students import read_student_dataframe, student_condition_mask

class QuestionSaveRequest(BaseModel):
    filename: str
    content: str
    append: bool = True

class UpdateCorrectedRequest(BaseModel):
    question_files: List[str]
    datafile: str

class ConfigSaveRequest(BaseModel):
    config: GenerateConfig


class ProgressCallback:
    def __init__(self, task_id, manager=task_manager):
        self.task_id = task_id
        self.manager = manager
        
    def __call__(self, current, total, message):
        self.manager.update_task(self.task_id, current, total, message)

class WarningCallback:
    def __init__(self, task_id, manager=task_manager):
        self.task_id = task_id
        self.manager = manager

    def __call__(self, warning):
        self.manager.add_warning(self.task_id, warning)

router = APIRouter()
DATA_DIR = os.environ.get("DATA_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data")))
MAX_CONFIG_SIZE = 1024 * 1024
MAX_ARCHIVE_SIZE = 100 * 1024 * 1024
MAX_ARCHIVE_FILES = 300
MAX_ARCHIVE_FILE_SIZE = 50 * 1024 * 1024
MAX_ARCHIVE_TOTAL_SIZE = 250 * 1024 * 1024
SUPPORTED_ARCHIVE_SUFFIXES = {".md", ".pdf", ".png", ".jpg", ".jpeg", ".eps"}
PACKAGE_FORMAT = "omrexams-package"
PACKAGE_FORMAT_VERSION = 1
PACKAGE_MANIFEST = "manifest.json"
MARKDOWN_IMAGE = re.compile(r"(!\[[^\]]*\]\()([^)]+)(\))")
LATEX_IMAGE = re.compile(r"(\\includegraphics(?:\[[^\]]*\])?\{)([^}]+)(\})")


def _load_yaml_config(contents: bytes):
    if len(contents) > MAX_CONFIG_SIZE:
        raise HTTPException(status_code=413, detail="Il file YAML supera il limite di 1 MiB")
    try:
        config = yaml.safe_load(contents.decode("utf-8-sig"))
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise HTTPException(status_code=400, detail=f"Config YAML non valido: {exc}") from exc
    if not isinstance(config, dict):
        raise HTTPException(status_code=400, detail="La configurazione YAML deve contenere un oggetto")
    return config


def _config_warnings(config):
    warnings = []
    if isinstance(config.get("exam"), dict) and config["exam"].get("grading_scale") is not None:
        warnings.append("exam.grading_scale è conservato ma non applicato dalla generazione web.")
    if isinstance(config.get("excel"), dict) and config["excel"].get("encoding") is not None:
        warnings.append("excel.encoding è conservato ma non applicato ai file Excel.")
    return warnings


def _collect_question_package_files(questions_dir):
    files = []
    if not os.path.isdir(questions_dir):
        return files

    for current_dir, directories, filenames in os.walk(questions_dir, followlinks=False):
        directories[:] = sorted(
            directory for directory in directories
            if not directory.startswith(".")
            and not os.path.islink(os.path.join(current_dir, directory))
        )
        for filename in sorted(filenames):
            if filename.startswith("."):
                continue
            file_path = os.path.join(current_dir, filename)
            suffix = os.path.splitext(filename)[1].lower()
            if suffix not in SUPPORTED_ARCHIVE_SUFFIXES or os.path.islink(file_path):
                continue
            if not os.path.isfile(file_path):
                continue
            relative_path = os.path.relpath(file_path, questions_dir).replace(os.sep, "/")
            files.append((relative_path, file_path, suffix == ".md"))
    return sorted(files)


def _write_package_bytes(archive, archive_path, contents, current_total):
    size = len(contents)
    if size > MAX_ARCHIVE_FILE_SIZE:
        raise HTTPException(status_code=413, detail=f"File troppo grande per il package: {archive_path}")
    if current_total + size > MAX_ARCHIVE_TOTAL_SIZE:
        raise HTTPException(status_code=413, detail="Il package supera il limite di 250 MiB")
    archive.writestr(archive_path, contents)
    return {
        "path": archive_path,
        "size": size,
        "sha256": hashlib.sha256(contents).hexdigest(),
    }, current_total + size


def _write_package_file(archive, source_path, archive_path, current_total):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(source_path, flags)
    except OSError as exc:
        raise HTTPException(
            status_code=409, detail=f"File non disponibile durante l'export: {archive_path}"
        ) from exc

    digest = hashlib.sha256()
    size = 0
    with os.fdopen(descriptor, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise HTTPException(status_code=400, detail=f"File non regolare: {archive_path}")
        with archive.open(archive_path, "w", force_zip64=True) as target:
            while chunk := source.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_ARCHIVE_FILE_SIZE:
                    raise HTTPException(
                        status_code=413, detail=f"File troppo grande per il package: {archive_path}"
                    )
                if current_total + size > MAX_ARCHIVE_TOTAL_SIZE:
                    raise HTTPException(status_code=413, detail="Il package supera il limite di 250 MiB")
                digest.update(chunk)
                target.write(chunk)

    return {
        "path": archive_path,
        "size": size,
        "sha256": digest.hexdigest(),
    }, current_total + size


def _build_questions_package(request: PackageExportRequest):
    questions_dir = os.path.realpath(os.path.join(DATA_DIR, "questions"))
    files = _collect_question_package_files(questions_dir)
    if not any(is_markdown for _, _, is_markdown in files):
        raise HTTPException(status_code=400, detail="Non ci sono file Markdown da esportare")
    if len(files) + 2 > MAX_ARCHIVE_FILES:
        raise HTTPException(
            status_code=413,
            detail=f"Il package supera il limite di {MAX_ARCHIVE_FILES} file",
        )

    config = request.config.model_dump(by_alias=True, exclude_none=True)
    config, template_assets = _prepare_template_assets(config, "config", DATA_DIR, missing_ok=True)
    warnings = set()
    markdown_paths = {
        relative_path for relative_path, _, is_markdown in files if is_markdown
    }
    package_paths = {relative_path for relative_path, _, _ in files}
    config_package_paths = {f"questions/{path}" for path in package_paths} | set(template_assets)

    for rule in question_rules(config):
        source_name = rule.get("from")
        if not isinstance(source_name, str):
            raise HTTPException(status_code=400, detail="Regola domande senza un percorso valido")
        normalized_source = _safe_archive_path(source_name)
        if PurePosixPath(normalized_source).suffix.lower() != ".md":
            raise HTTPException(status_code=400, detail=f"Il percorso non è Markdown: {source_name}")
        is_pattern = any(character in normalized_source for character in "*?[")
        if not is_pattern and normalized_source not in markdown_paths:
            warnings.add(f"File di domande non trovato: {source_name}")
        rule["from"] = f"../questions/{normalized_source}"

    for key in ("header", "footer", "preamble"):
        if isinstance(config.get(key), str):
            config[key] = _rewrite_archive_images(
                config[key], "", config_package_paths, "..", warnings,
                missing_prefix="questions",
            )

    metadata = {
        key: value.strip()
        for key, value in request.metadata.model_dump(exclude_none=True).items()
        if isinstance(value, str) and value.strip()
    }
    try:
        config_files = configuration_files(config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if len(files) + len(config_files) + len(template_assets) + 1 > MAX_ARCHIVE_FILES:
        raise HTTPException(status_code=413, detail=f"Il package supera il limite di {MAX_ARCHIVE_FILES} file")
    package = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024, mode="w+b")
    try:
        file_records = []
        total_size = 0
        with zipfile.ZipFile(
            package, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            for path, text in config_files.items():
                config_record, total_size = _write_package_bytes(
                    archive, f"config/{path}", text.encode("utf-8"), total_size
                )
                file_records.append(config_record)

            for archive_path, source_path in template_assets.items():
                record, total_size = _write_package_file(
                    archive, source_path, archive_path, total_size,
                )
                file_records.append(record)

            for relative_path, source_path, is_markdown in files:
                archive_path = f"questions/{relative_path}"
                if is_markdown:
                    try:
                        with open(source_path, "r", encoding="utf-8-sig") as source:
                            content = source.read()
                    except UnicodeDecodeError as exc:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Il file Markdown non è UTF-8: {relative_path}",
                        ) from exc
                    content = _rewrite_archive_images(
                        content, "", package_paths, "questions", warnings
                    )
                    record, total_size = _write_package_bytes(
                        archive, archive_path, content.encode("utf-8"), total_size
                    )
                else:
                    record, total_size = _write_package_file(
                        archive, source_path, archive_path, total_size
                    )
                file_records.append(record)

            manifest = {
                "format": PACKAGE_FORMAT,
                "format_version": PACKAGE_FORMAT_VERSION,
                "created_at": dt.now(timezone.utc).isoformat(timespec="seconds"),
                "exam_title": request.config.exam.name or "",
                "metadata": metadata,
                "files": file_records,
                "warnings": sorted(warnings),
            }
            manifest_contents = json.dumps(
                manifest, ensure_ascii=False, indent=2
            ).encode("utf-8")
            if len(manifest_contents) > MAX_CONFIG_SIZE:
                raise HTTPException(status_code=413, detail="Il manifest supera il limite di 1 MiB")
            if total_size + len(manifest_contents) > MAX_ARCHIVE_TOTAL_SIZE:
                raise HTTPException(status_code=413, detail="Il package supera il limite di 250 MiB")
            archive.writestr(PACKAGE_MANIFEST, manifest_contents)

        if package.tell() > MAX_ARCHIVE_SIZE:
            raise HTTPException(status_code=413, detail="Lo ZIP esportato supera il limite di 100 MiB")
        package.seek(0)
        return package, sorted(warnings)
    except Exception:
        package.close()
        raise


def _stream_package(package):
    try:
        while chunk := package.read(64 * 1024):
            yield chunk
    finally:
        package.close()


def _safe_archive_path(name):
    if not name or "\x00" in name or "\\" in name:
        raise HTTPException(status_code=400, detail=f"Percorso non valido nello ZIP: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise HTTPException(status_code=400, detail=f"Percorso non sicuro nello ZIP: {name}")
    if path.parts and re.match(r"^[A-Za-z]:", path.parts[0]):
        raise HTTPException(status_code=400, detail=f"Percorso non sicuro nello ZIP: {name}")
    return path.as_posix()

def _archive_wrapper_prefix(infos):
    paths = []
    for info in infos:
        if info.is_dir():
            continue
        path = _safe_archive_path(info.filename)
        if path.startswith("__MACOSX/") or posixpath.basename(path) == ".DS_Store" or posixpath.basename(path).startswith("._"):
            continue
        if PurePosixPath(path).suffix.lower() in {".xls", ".xlsx"}:
            continue
        paths.append(path)
    if not paths or any("/" not in path for path in paths):
        return ""
    roots = {path.split("/", 1)[0] for path in paths}
    if len(roots) == 1:
        return f"{roots.pop()}/"
    return ""


def _archive_reference_path(target, base_dir, archive_files):
    target = target.strip()
    if not target or target.startswith(("/", "\\")) or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
        return None
    target_path = target.split("#", 1)[0].split("?", 1)[0]
    target_path = unquote(target_path)
    candidates = [
        posixpath.normpath(posixpath.join(base_dir, target_path)),
        posixpath.normpath(target_path),
    ]
    for candidate in candidates:
        if candidate != ".." and not candidate.startswith("../") and candidate in archive_files:
            return candidate
    target_basename = PurePosixPath(target_path).name.casefold()
    basename_matches = [
        path for path in archive_files
        if PurePosixPath(path).name.casefold() == target_basename
    ]
    if len(basename_matches) == 1:
        return basename_matches[0]
    return None


def _rewrite_archive_images(
    content, base_dir, archive_files, import_dir, warnings, missing_prefix=None,
    destinations=None,
):
    import_prefix = f"{import_dir}/" if import_dir else ""
    placeholder_prefix = (
        f"{missing_prefix}/" if missing_prefix is not None else import_prefix
    )

    def rewrite(match):
        target = match.group(2).strip()
        bracketed = target.startswith("<") and target.endswith(">")
        raw_path = target[1:-1] if bracketed else target.split(None, 1)[0]
        archive_path = _archive_reference_path(raw_path, base_dir, archive_files)
        if archive_path is None:
            is_url = bool(re.match(r"^https?://", raw_path, re.IGNORECASE))
            if raw_path and not is_url:
                warnings.add(f"Immagine non trovata nei file del package: {raw_path}")
                rewritten = f"{placeholder_prefix}__missing_asset__{PurePosixPath(raw_path).suffix}"
            else:
                return match.group(0)
        else:
            rewritten = import_prefix + (
                destinations[archive_path] if destinations is not None else archive_path
            )
        remainder = "" if bracketed else target[len(raw_path):]
        new_target = f"<{rewritten}>" if bracketed else f"{quote(rewritten, safe='/')}{remainder}"
        return f"{match.group(1)}{new_target}{match.group(3)}"

    def rewrite_latex(match):
        target = match.group(2).strip()
        archive_path = _archive_reference_path(target, base_dir, archive_files)
        if archive_path is None:
            is_url = bool(re.match(r"^https?://", target, re.IGNORECASE))
            if target and not is_url:
                warnings.add(f"Immagine non trovata nei file del package: {target}")
                return f"{match.group(1)}{placeholder_prefix}__missing_asset__{PurePosixPath(target).suffix}{match.group(3)}"
            return match.group(0)
        destination = destinations[archive_path] if destinations is not None else archive_path
        return f"{match.group(1)}{import_prefix}{destination}{match.group(3)}"

    content = MARKDOWN_IMAGE.sub(rewrite, content)
    return LATEX_IMAGE.sub(rewrite_latex, content)

def _normalize_imported_config_assets(config):
    questions_dir = os.path.realpath(os.path.join(DATA_DIR, "questions"))

    def normalize_target(target):
        bracketed = target.startswith("<") and target.endswith(">")
        raw_path = target[1:-1] if bracketed else target.split(None, 1)[0]
        path = raw_path.split("#", 1)[0].split("?", 1)[0]
        if not re.match(r"^import_[0-9a-f]{12}/", path):
            return None
        candidate = os.path.realpath(
            os.path.join(questions_dir, *PurePosixPath(path).parts)
        )
        if os.path.commonpath((questions_dir, candidate)) != questions_dir or not os.path.isfile(candidate):
            return None
        normalized = f"questions/{path}{raw_path[len(path):]}"
        remainder = "" if bracketed else target[len(raw_path):]
        return f"<{normalized}>" if bracketed else f"{normalized}{remainder}"

    def rewrite_markdown(match):
        target = match.group(2).strip()
        normalized = normalize_target(target)
        if normalized is None:
            return match.group(0)
        return f"{match.group(1)}{normalized}{match.group(3)}"

    def rewrite_latex(match):
        target = match.group(2).strip()
        normalized = normalize_target(target)
        if normalized is None:
            return match.group(0)
        return f"{match.group(1)}{normalized}{match.group(3)}"

    for key in ("header", "footer", "preamble"):
        if isinstance(config.get(key), str):
            config[key] = MARKDOWN_IMAGE.sub(rewrite_markdown, config[key])
            config[key] = LATEX_IMAGE.sub(rewrite_latex, config[key])
    return config


def _include_question_symbol_packages(config):
    packages = config.setdefault("packages", {})
    if not isinstance(packages, dict) or "wasysym" in packages:
        return config

    circle_symbol = re.compile(r"\\CIRCLE\b")
    text_fields = ("header", "footer", "preamble")
    if any(
        circle_symbol.search(config.get(key, ""))
        for key in text_fields
        if isinstance(config.get(key), str)
    ):
        packages["wasysym"] = ""
        return config

    questions_dir = os.path.realpath(os.path.join(DATA_DIR, "questions"))
    for rule in question_rules(config):
        source = rule.get("from")
        if not isinstance(source, str):
            continue
        for question_path in glob.glob(
            os.path.join(questions_dir, source), recursive=True
        ):
            resolved_path = os.path.realpath(question_path)
            if (
                os.path.commonpath((questions_dir, resolved_path)) != questions_dir
                or not os.path.isfile(resolved_path)
                or PurePosixPath(resolved_path).suffix.lower() != ".md"
            ):
                continue
            with open(resolved_path, "r", encoding="utf-8") as question_file:
                if any(circle_symbol.search(line) for line in question_file):
                    packages["wasysym"] = ""
                    return config
    return config


def _filter_student_dataframe(df, student_filter):
    filtered = df[student_condition_mask(df, student_filter.model_dump())]
    if filtered.empty:
        raise ValueError("Il filtro Excel non ha selezionato nessuno studente.")
    return filtered


def _read_archive_entry(archive, info, max_size):
    contents = bytearray()
    try:
        with archive.open(info) as source:
            while chunk := source.read(1024 * 1024):
                contents.extend(chunk)
                if len(contents) > max_size:
                    raise HTTPException(status_code=413, detail=f"File troppo grande nello ZIP: {info.filename}")
    except (zipfile.BadZipFile, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail="Archivio ZIP corrotto o non supportato") from exc
    return bytes(contents)


def _file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()

def _prepare_template_assets(config, prefix, source_root, missing_ok=False):
    result = deepcopy(config)
    assets = {}
    root = os.path.realpath(source_root)

    def asset_reference(path):
        decoded = unquote(path)
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", decoded):
            return path
        source = os.path.realpath(os.path.join(root, decoded))
        if not os.path.isfile(source) and not decoded.startswith("questions/"):
            source = os.path.realpath(os.path.join(root, "questions", decoded))
        if os.path.commonpath((root, source)) != root or not os.path.isfile(source):
            if missing_ok:
                return path
            raise HTTPException(400, f"Immagine del template non trovata: {path}")
        suffix = os.path.splitext(source)[1].lower()
        if suffix not in SUPPORTED_ARCHIVE_SUFFIXES - {".md"}:
            raise HTTPException(400, f"Formato immagine del template non supportato: {path}")
        destination = f"{prefix}/assets/{_file_hash(source)[:24]}{suffix}"
        assets[destination] = source
        if suffix == ".pdf" and os.path.isfile(source + ".png"):
            assets[destination + ".png"] = source + ".png"
        return quote(destination, safe="/")

    def markdown(match):
        target = match.group(2).strip()
        bracketed = target.startswith("<") and target.endswith(">")
        path = target[1:-1] if bracketed else target.split(None, 1)[0]
        destination = asset_reference(path)
        return match.group(1) + (
            f"<{destination}>" if bracketed else destination + target[len(path):]
        ) + match.group(3)

    for field in ("header", "footer", "preamble"):
        if isinstance(result.get(field), str):
            result[field] = MARKDOWN_IMAGE.sub(markdown, result[field])
            result[field] = LATEX_IMAGE.sub(
                lambda match: match.group(1) + asset_reference(match.group(2)) + match.group(3),
                result[field],
            )
    return result, assets


def _write_template_assets(assets, prefix, directory):
    for destination, source in assets.items():
        relative = posixpath.relpath(destination, prefix)
        target = os.path.join(directory, relative)
        if os.path.realpath(target) == os.path.realpath(source):
            continue
        if os.path.islink(target) or os.path.islink(os.path.dirname(target)):
            raise HTTPException(400, "Collegamento simbolico non ammesso negli asset dei template.")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if os.path.isfile(target):
            if _file_hash(target) != _file_hash(source):
                raise HTTPException(409, f"Asset del template gia' presente ma diverso: {destination}")
            continue
        with open(source, "rb") as input_file, open(target, "xb") as output_file:
            shutil.copyfileobj(input_file, output_file)


def _save_modular_configuration(config, directory):
    prefix = os.path.relpath(directory, DATA_DIR).replace(os.sep, "/")
    prepared, assets = _prepare_template_assets(config, prefix, DATA_DIR)
    _write_template_assets(assets, prefix, directory)
    save_config_directory(prepared, directory)
    return prepared


def _dispatch_native_package(staging, library, markdown, config, config_parent,
                             import_dir, conflicts, warnings, hashes):
    if not config:
        raise HTTPException(400, "Il package OMRExams deve contenere una configurazione.")
    template_entries = {name for name in library if name.startswith("config/assets/")}
    library = library - template_entries
    if not library or any(not name.startswith("questions/") for name in library):
        raise HTTPException(400, "I file della libreria devono trovarsi in questions/ nel package.")
    canonical = {name: _safe_archive_path(name[len("questions/"):]) for name in library}
    destinations = dict(canonical)
    existing_hashes = {}
    for name, relative in canonical.items():
        target = _resolve_question_asset(relative)
        if os.path.exists(target):
            if not os.path.isfile(target):
                raise HTTPException(400, f"La destinazione non e' un file: questions/{relative}")
            existing_hashes[name] = _file_hash(target)

    def question_source(rule):
        source = rule.get("from")
        if not isinstance(source, str):
            raise HTTPException(400, "Regola domande senza percorso valido.")
        if source.startswith(("/", "\\")) or "\\" in source:
            warnings.add(f"Percorso domanda non sicuro nel package: {source}")
            return "questions/__invalid__.md"
        candidate = posixpath.normpath(posixpath.join(config_parent, source))
        if not candidate.startswith("questions/"):
            candidate = posixpath.normpath("questions/" + source)
        if not candidate.startswith("questions/") or candidate.startswith("questions/../"):
            warnings.add(f"Percorso domanda non sicuro nel package: {source}")
            return "questions/__invalid__.md"
        return candidate

    patterns = []
    for rule in question_rules(config):
        candidate = question_source(rule)
        if any(character in candidate for character in "*?["):
            patterns.append([
                os.path.relpath(path, staging).replace(os.sep, "/")
                for path in glob.glob(os.path.join(staging, candidate))
                if os.path.relpath(path, staging).replace(os.sep, "/") in markdown
            ])

    def text(name):
        try:
            with open(os.path.join(staging, name), encoding="utf-8-sig") as source:
                contents = source.read()
        except UnicodeDecodeError as exc:
            raise HTTPException(400, f"Il file Markdown non e' UTF-8: {name}") from exc
        return _rewrite_archive_images(
            contents, posixpath.dirname(name), library, "", warnings,
            destinations=destinations,
        )

    def rebase_config():
        result = deepcopy(config)
        for rule in question_rules(result):
            candidate = question_source(rule)
            relative = candidate[len("questions/"):]
            if candidate in destinations:
                rule["from"] = destinations[candidate]
            elif any(character in candidate for character in "*?["):
                matches = [
                    os.path.relpath(path, staging).replace(os.sep, "/")
                    for path in glob.glob(os.path.join(staging, candidate))
                    if os.path.relpath(path, staging).replace(os.sep, "/") in markdown
                ]
                rule["from"] = (
                    f"{import_dir}/{relative}"
                    if any(destinations[name] != canonical[name] for name in matches)
                    else relative
                )
            else:
                warnings.add(f"File di domande non trovato nello ZIP: {rule['from']}")
                rule["from"] = relative
        for field in ("header", "footer", "preamble"):
            if isinstance(result.get(field), str):
                result[field] = _rewrite_archive_images(
                    result[field], config_parent, library | template_entries, "", warnings,
                )
        return result

    differing = set()
    while True:
        changed = False
        for name in library:
            if destinations[name] != canonical[name] or name not in existing_hashes:
                continue
            incoming_hash = hashlib.sha256(text(name).encode("utf-8")).hexdigest() if name in markdown else hashes[name]
            if incoming_hash != existing_hashes[name]:
                differing.add("questions/" + canonical[name])
                if conflicts == "copy":
                    destinations[name] = f"{import_dir}/{canonical[name]}"
                    changed = True
        for group in patterns:
            if any(destinations[name] != canonical[name] for name in group):
                for name in group:
                    destination = f"{import_dir}/{canonical[name]}"
                    if destinations[name] != destination:
                        destinations[name] = destination
                        changed = True
        if not changed:
            break

    imported_config = rebase_config()
    exam = imported_config.get("exam")
    if not isinstance(exam, dict) or not isinstance(exam.get("name"), str):
        raise HTTPException(400, "Il package deve indicare il nome dell'esame.")
    folder = _exam_folder(exam["name"])
    if folder in {"questions", "students", "backup", "configs", "scans", "sorted", "corrected"}:
        raise HTTPException(400, "Il nome dell'esame corrisponde a una directory riservata.")
    directory = _configuration_working_dir(folder)
    config_target = os.path.join(directory, "config")
    imported_config, template_assets = _prepare_template_assets(
        imported_config, f"{folder}/config", staging,
    )
    existing_config = None
    for relative in ("config/config.yaml", "config.yaml"):
        if os.path.isfile(os.path.join(directory, relative)):
            try:
                existing_config = load_config(os.path.join(directory, relative))
            except (OSError, UnicodeError, ValueError) as exc:
                raise HTTPException(400, f"Configurazione esistente non leggibile: {exc}") from exc
            break
    config_differs = (existing_config is not None and existing_config != imported_config) or (
        os.path.exists(config_target) and existing_config is None
    )
    if config_differs:
        differing.add(f"{folder}/config")
    if differing and conflicts == "ask":
        raise HTTPException(409, {"code": "package_conflicts", "files": sorted(differing)})
    if config_differs and conflicts == "keep":
        if existing_config is None:
            raise HTTPException(400, "La directory config esistente non contiene una configurazione leggibile.")
        imported_config = existing_config
    elif config_differs:
        imported_config["exam"]["name"] += f" ({import_dir})"
        folder = _exam_folder(imported_config["exam"]["name"])
        config_target = os.path.join(_configuration_working_dir(folder), "config")
        renamed_config = rebase_config()
        renamed_config["exam"]["name"] = imported_config["exam"]["name"]
        imported_config, template_assets = _prepare_template_assets(
            renamed_config, f"{folder}/config", staging,
        )

    config_stage = tempfile.mkdtemp(prefix=".package-config-", dir=DATA_DIR)
    created = []
    committed = False
    try:
        needs_config = not os.path.isfile(os.path.join(config_target, "config.yaml"))
        if needs_config:
            _write_template_assets(
                template_assets, f"{folder}/config", os.path.join(config_stage, "config"),
            )
            save_config_directory(imported_config, os.path.join(config_stage, "config"))
        for name, relative in destinations.items():
            if relative == canonical[name] and name in existing_hashes:
                continue
            target = _resolve_question_asset(relative, create_parent=True)
            descriptor, temporary = tempfile.mkstemp(prefix=".package-", dir=os.path.dirname(target))
            try:
                with os.fdopen(descriptor, "wb") as output:
                    if name in markdown:
                        output.write(text(name).encode("utf-8"))
                    else:
                        with open(os.path.join(staging, name), "rb") as source:
                            shutil.copyfileobj(source, output)
                os.link(temporary, target)
                created.append(target)
            finally:
                os.unlink(temporary)
        if needs_config:
            os.makedirs(os.path.dirname(config_target), exist_ok=True)
            if os.path.exists(config_target):
                raise FileExistsError(config_target)
            os.rename(os.path.join(config_stage, "config"), config_target)
        committed = True
    finally:
        if not committed:
            for target in created:
                os.unlink(target)
        shutil.rmtree(config_stage)
    return {
        "directory": "",
        "files": sorted(destinations[name] for name in markdown),
        "config": imported_config,
        "config_folder": folder,
        "reused_files": sorted(canonical[name] for name in existing_hashes
                               if destinations[name] == canonical[name]),
    }


def _import_questions_archive(contents: bytes, conflicts="ask"):
    if conflicts not in {"ask", "keep", "copy"}:
        raise HTTPException(400, "Gestione dei conflitti non valida.")
    if len(contents) > MAX_ARCHIVE_SIZE:
        raise HTTPException(status_code=413, detail="Lo ZIP supera il limite di 100 MiB")

    try:
        archive = zipfile.ZipFile(io.BytesIO(contents))
    except zipfile.BadZipFile as exc:
        raise HTTPException(status_code=400, detail="Il file caricato non è uno ZIP valido") from exc

    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_ARCHIVE_FILES:
            raise HTTPException(status_code=413, detail=f"Lo ZIP contiene più di {MAX_ARCHIVE_FILES} elementi")

        wrapper_prefix = _archive_wrapper_prefix(infos)
        archive_entries = {}
        config_paths = []
        manifest_paths = []
        seen_archive_paths = set()
        total_size = 0
        for info in infos:
            if info.is_dir():
                continue
            name = _safe_archive_path(info.filename)
            if name.startswith("__MACOSX/") or posixpath.basename(name) == ".DS_Store" or posixpath.basename(name).startswith("._"):
                continue
            if wrapper_prefix and name.startswith(wrapper_prefix):
                name = _safe_archive_path(name[len(wrapper_prefix):])
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise HTTPException(status_code=400, detail=f"Lo ZIP contiene un collegamento simbolico: {name}")
            if name in seen_archive_paths:
                raise HTTPException(status_code=400, detail=f"Lo ZIP contiene un percorso duplicato: {name}")
            seen_archive_paths.add(name)
            suffix = PurePosixPath(name).suffix.lower()
            if suffix in {".xls", ".xlsx"}:
                continue
            if PurePosixPath(name).name.lower() in ("config.yaml", "config.yml"):
                config_paths.append(name)
                if info.file_size > MAX_CONFIG_SIZE:
                    raise HTTPException(status_code=413, detail="Il config.yaml nello ZIP supera 1 MiB")
            elif PurePosixPath(name).name.lower() == PACKAGE_MANIFEST:
                if name != PACKAGE_MANIFEST:
                    raise HTTPException(status_code=400, detail="manifest.json deve trovarsi nella radice dello ZIP")
                manifest_paths.append(name)
                if info.file_size > MAX_CONFIG_SIZE:
                    raise HTTPException(status_code=413, detail="Il manifest supera il limite di 1 MiB")
            elif suffix not in SUPPORTED_ARCHIVE_SUFFIXES | {".yaml", ".yml"}:
                raise HTTPException(status_code=400, detail=f"Tipo di file non supportato nello ZIP: {name}")
            if info.file_size > MAX_ARCHIVE_FILE_SIZE:
                raise HTTPException(status_code=413, detail=f"File troppo grande nello ZIP: {name}")
            total_size += info.file_size
            if total_size > MAX_ARCHIVE_TOTAL_SIZE:
                raise HTTPException(status_code=413, detail="Il contenuto estratto supera il limite di 250 MiB")
            archive_entries[name] = info

        if len(config_paths) > 1:
            raise HTTPException(status_code=400, detail="Lo ZIP contiene più di un file config.yaml")
        if len(manifest_paths) > 1:
            raise HTTPException(status_code=400, detail="Lo ZIP contiene più di un manifest.json")
        markdown_files = {name for name in archive_entries if PurePosixPath(name).suffix.lower() == ".md"}
        if not markdown_files:
            raise HTTPException(status_code=400, detail="Lo ZIP deve contenere almeno un file Markdown")

        config_path = config_paths[0] if config_paths else None
        manifest_path = manifest_paths[0] if manifest_paths else None
        config_contents = (
            _read_archive_entry(archive, archive_entries[config_path], MAX_CONFIG_SIZE)
            if config_path else None
        )
        manifest = None
        manifest_contents = None
        if manifest_path:
            manifest_contents = _read_archive_entry(
                archive, archive_entries[manifest_path], MAX_CONFIG_SIZE
            )
            try:
                manifest = json.loads(manifest_contents.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise HTTPException(status_code=400, detail="manifest.json non è valido") from exc
            if not isinstance(manifest, dict):
                raise HTTPException(status_code=400, detail="manifest.json deve contenere un oggetto")
            if manifest.get("format") == PACKAGE_FORMAT and manifest.get("format_version") != PACKAGE_FORMAT_VERSION:
                raise HTTPException(status_code=400, detail="Versione del package OMRExams non supportata")
        is_omrexams_package = manifest is not None and manifest.get("format") == PACKAGE_FORMAT
        config = (
            _load_yaml_config(config_contents) if config_contents is not None else None
        )
        import_dir = f"import_{uuid.uuid4().hex[:12]}"
        questions_dir = os.path.abspath(os.path.join(DATA_DIR, "questions"))
        os.makedirs(questions_dir, exist_ok=True)
        staging_dir = tempfile.mkdtemp(prefix=".import-", dir=questions_dir)
        final_dir = os.path.join(questions_dir, import_dir)
        warning_set = set(_config_warnings(config or {}))
        if manifest and is_omrexams_package:
            package_warnings = manifest.get("warnings", [])
            if isinstance(package_warnings, list):
                warning_set.update(warning for warning in package_warnings if isinstance(warning, str))
            else:
                warning_set.add("Elenco avvisi del manifest non valido.")
        elif manifest:
            warning_set.add("manifest.json presente ma non riconosciuto; metadati ignorati.")
        manifest_metadata = {}
        if is_omrexams_package:
            metadata = manifest.get("metadata")
            metadata_limits = {
                "description": 4000,
                "course": 500,
                "author": 500,
                "notes": 4000,
            }
            if isinstance(metadata, dict):
                manifest_metadata = {
                    key: metadata[key][:limit]
                    for key, limit in metadata_limits.items()
                    if isinstance(metadata.get(key), str)
                }
            elif metadata is not None:
                warning_set.add("Metadati del manifest non validi.")
        config_parent = posixpath.dirname(config_path or "")
        actual_total_size = len(config_contents or b"") + len(manifest_contents or b"")
        actual_hashes = {}
        if config_path and config_contents is not None:
            actual_hashes[config_path] = hashlib.sha256(config_contents).hexdigest()
        try:
            for name, info in archive_entries.items():
                if name in (config_path, manifest_path):
                    continue
                target_path = os.path.join(staging_dir, *PurePosixPath(name).parts)
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                digest = hashlib.sha256()
                with archive.open(info) as source, open(target_path, "xb") as target:
                    actual_file_size = 0
                    while chunk := source.read(1024 * 1024):
                        actual_file_size += len(chunk)
                        actual_total_size += len(chunk)
                        if actual_file_size > MAX_ARCHIVE_FILE_SIZE:
                            raise HTTPException(status_code=413, detail=f"File troppo grande nello ZIP: {name}")
                        if actual_total_size > MAX_ARCHIVE_TOTAL_SIZE:
                            raise HTTPException(status_code=413, detail="Il contenuto estratto supera il limite di 250 MiB")
                        digest.update(chunk)
                        target.write(chunk)
                actual_hashes[name] = digest.hexdigest()

            part_names = set()
            if config is not None:
                try:
                    part_names = {
                        posixpath.normpath(posixpath.join(config_parent, reference))
                        for reference in config_part_paths(config)
                    }
                    config = resolve_config(config, os.path.join(staging_dir, config_parent))
                except (OSError, UnicodeError, ValueError) as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                markdown_files -= part_names
                if not markdown_files:
                    raise HTTPException(status_code=400, detail="Lo ZIP deve contenere almeno un file di domande Markdown")
                for name in part_names:
                    os.unlink(os.path.join(staging_dir, *PurePosixPath(name).parts))

            if is_omrexams_package:
                expected_hashes = {}
                records = manifest.get("files", [])
                if not isinstance(records, list):
                    warning_set.add("Elenco file del manifest non valido.")
                    records = []
                for record in records:
                    if not isinstance(record, dict):
                        continue
                    path = record.get("path")
                    digest = record.get("sha256")
                    if not isinstance(path, str) or not isinstance(digest, str):
                        continue
                    try:
                        normalized_path = _safe_archive_path(path)
                    except HTTPException:
                        warning_set.add("Il manifest contiene un percorso non valido.")
                        continue
                    if normalized_path in expected_hashes:
                        warning_set.add(f"Percorso duplicato nel manifest: {normalized_path}")
                        continue
                    expected_hashes[normalized_path] = digest
                for path, digest in actual_hashes.items():
                    if path not in expected_hashes:
                        warning_set.add(f"File non elencato nel manifest: {path}")
                    elif expected_hashes[path] != digest:
                        warning_set.add(f"Hash SHA-256 non corrispondente: {path}")
                for path in expected_hashes.keys() - actual_hashes.keys():
                    warning_set.add(f"File del manifest assente nello ZIP: {path}")

                library = set(archive_entries) - part_names - {config_path, manifest_path}
                result = _dispatch_native_package(
                    staging_dir, library, markdown_files, config, config_parent,
                    import_dir, conflicts, warning_set, actual_hashes,
                )
                shutil.rmtree(staging_dir)
                return {
                    **result, "metadata": manifest_metadata, "warnings": sorted(warning_set),
                }

            for name in markdown_files:
                source_path = os.path.join(staging_dir, *PurePosixPath(name).parts)
                try:
                    with open(source_path, "r", encoding="utf-8-sig") as source:
                        markdown = source.read()
                except UnicodeDecodeError as exc:
                    raise HTTPException(status_code=400, detail=f"Il file Markdown non è UTF-8: {name}") from exc
                rewritten = _rewrite_archive_images(
                    markdown, posixpath.dirname(name),
                    set(archive_entries) - {path for path in (config_path, manifest_path) if path},
                    import_dir, warning_set
                )
                with open(source_path, "w", encoding="utf-8") as target:
                    target.write(rewritten)

            if config:
                rules = list(question_rules(config))
                if isinstance(rules, list):
                    for rule in rules:
                        if not isinstance(rule, dict) or not isinstance(rule.get("from"), str):
                            continue
                        source_name = rule["from"]
                        if source_name.startswith(("/", "\\")) or "\\" in source_name:
                            warning_set.add(f"Percorso domanda non relativo: {source_name}")
                            rule["from"] = f"{import_dir}/__invalid__.md"
                            continue
                        candidate = posixpath.normpath(posixpath.join(config_parent, source_name))
                        if candidate == ".." or candidate.startswith("../") or candidate.startswith("/"):
                            warning_set.add(f"Percorso domanda non sicuro nello ZIP: {source_name}")
                            rule["from"] = f"{import_dir}/__invalid__.md"
                            continue
                        is_pattern = any(character in candidate for character in "*?[")
                        if not is_pattern and candidate not in markdown_files and source_name in markdown_files:
                            candidate = source_name
                        if not is_pattern and candidate not in markdown_files:
                            warning_set.add(f"File di domande non trovato nello ZIP: {source_name}")
                        rule["from"] = f"{import_dir}/{candidate}"
                for key in ("header", "footer", "preamble"):
                    if isinstance(config.get(key), str):
                        config[key] = _rewrite_archive_images(
                            config[key], config_parent,
                            set(archive_entries) - {path for path in (config_path, manifest_path) if path},
                            f"questions/{import_dir}", warning_set
                        )

            os.replace(staging_dir, final_dir)
        except (zipfile.BadZipFile, RuntimeError) as exc:
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail="Archivio ZIP corrotto o non supportato") from exc
        except Exception:
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise

        files = sorted(f"{import_dir}/{name}" for name in archive_entries if name in markdown_files)
        return {
            "directory": import_dir,
            "files": files,
            "config": config,
            "metadata": manifest_metadata if is_omrexams_package else None,
            "warnings": sorted(warning_set),
        }


def _resolve_question_asset(filename, create_parent=False):
    questions_dir = os.path.realpath(os.path.join(DATA_DIR, "questions"))
    if not filename or os.path.isabs(filename) or "\\" in filename:
        raise HTTPException(status_code=400, detail="Percorso del file di domande non valido")
    file_path = os.path.realpath(os.path.join(questions_dir, filename))
    if os.path.commonpath((questions_dir, file_path)) != questions_dir:
        raise HTTPException(status_code=400, detail="Percorso del file di domande non valido")
    if create_parent:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
    return file_path

def _resolve_question_file(filename, create_parent=False):
    if filename and not filename.endswith(".md"):
        filename += ".md"
    return _resolve_question_asset(filename, create_parent)

@router.get("/config")
def get_config(folder: str):
    working_dir = _configuration_working_dir(folder)
    for relative in ("config/config.yaml", "config.yaml"):
        config_path = os.path.join(working_dir, relative)
        if os.path.exists(config_path):
            try:
                return load_config(config_path)
            except (OSError, UnicodeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {}

def _configuration_working_dir(folder):
    if not folder or folder in (".", "..") or "/" in folder or "\\" in folder:
        raise HTTPException(status_code=400, detail="Nome della directory di configurazione non valido")
    root = os.path.realpath(DATA_DIR)
    directory = os.path.realpath(os.path.join(root, folder))
    if os.path.commonpath((root, directory)) != root or directory == root:
        raise HTTPException(status_code=400, detail="Directory di configurazione esterna ai dati")
    return directory

@router.post("/config/save")
def save_configuration(req: ConfigSaveRequest):
    config = req.config.model_dump(by_alias=True, exclude_none=True)
    folder = _exam_folder(req.config.exam.name)
    directory = _configuration_working_dir(folder)
    try:
        _save_modular_configuration(config, os.path.join(directory, "config"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Impossibile salvare la configurazione: {exc}") from exc
    return {"folder": folder, "path": "config/config.yaml"}

def _exam_folder(name):
    return re.sub(r'[<>:"/\\|?*]', '', name or "Esame_Generato").strip()

@router.get("/files")
def get_files():
    questions_dir = os.path.join(DATA_DIR, "questions")
    students_dir = os.path.join(DATA_DIR, "students")
    
    questions = []
    if os.path.isdir(questions_dir):
        questions = sorted(
            os.path.relpath(f, questions_dir).replace(os.sep, "/")
            for f in glob.glob(os.path.join(questions_dir, "**", "*.md"), recursive=True)
        )
        
    students = []
    if os.path.isdir(students_dir):
        students = [os.path.basename(f) for f in glob.glob(os.path.join(students_dir, "*.xls*"))]
        
    working_dirs = []
    jsons_by_dir = {}
    configs_by_dir = {}
    if os.path.exists(DATA_DIR):
        for item in os.listdir(DATA_DIR):
            item_path = os.path.join(DATA_DIR, item)
            if os.path.isdir(item_path) and item not in ["questions", "students", "backup", "configs", "scans", "sorted", "corrected"]:
                jsons = [os.path.basename(f) for f in glob.glob(os.path.join(item_path, "*.json"))]
                yamls = [os.path.basename(f) for f in glob.glob(os.path.join(item_path, "*.yaml"))]
                if os.path.isfile(os.path.join(item_path, "config", "config.yaml")):
                    yamls.insert(0, "config/config.yaml")
                if jsons or yamls:
                    working_dirs.append(item)
                    jsons_by_dir[item] = jsons
                    if yamls:
                        configs_by_dir[item] = yamls
        
    return {"questions": questions, "students": students, "working_dirs": working_dirs, "jsons_by_dir": jsons_by_dir, "configs_by_dir": configs_by_dir}

@router.post("/config/upload")
async def upload_config(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith((".yaml", ".yml")):
        raise HTTPException(status_code=400, detail="Carica un file .yaml o .yml")
    contents = await file.read(MAX_CONFIG_SIZE + 1)
    config = _load_yaml_config(contents)
    if list(config_part_paths(config)):
        raise HTTPException(status_code=400, detail="La configurazione contiene file separati: importa lo ZIP con tutte le parti")
    try:
        config = resolve_config(config, DATA_DIR)
    except (OSError, UnicodeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"config": config, "warnings": _config_warnings(config)}

def _student_file(filename):
    if not filename or filename != os.path.basename(filename) or "\\" in filename:
        raise HTTPException(status_code=400, detail="Nome del file studenti non valido")
    root = os.path.realpath(os.path.join(DATA_DIR, "students"))
    path = os.path.realpath(os.path.join(root, filename))
    if os.path.commonpath((root, path)) != root or not os.path.isfile(path):
        raise HTTPException(status_code=400, detail="File studenti non trovato")
    if os.path.splitext(filename)[1].lower() not in (".xls", ".xlsx"):
        raise HTTPException(status_code=400, detail="Il file studenti deve essere Excel")
    return path

@router.get("/student-columns")
def student_columns(filename: str, skip_rows: int = 0, on_column: int = 0, skip_until: str = ""):
    try:
        frame, first_data_row = read_student_dataframe(
            _student_file(filename),
            {"skip_rows": skip_rows, "on_column": on_column, "skip_until": skip_until},
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Impossibile leggere le colonne Excel: {exc}") from exc
    return {"columns": [str(column).strip() for column in frame.columns], "skip_rows": first_data_row - 2}

@router.post("/upload/questions-archive")
async def upload_questions_archive(file: UploadFile = File(...), conflicts: str = "ask"):
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Carica un archivio .zip")
    contents = await file.read(MAX_ARCHIVE_SIZE + 1)
    return _import_questions_archive(contents, conflicts)

@router.post("/questions/replacement/upload")
async def upload_question_replacement(file: UploadFile = File(...)):
    filename = file.filename or ""
    if (
        not filename.lower().endswith(".md")
        or PurePosixPath(filename).name != filename
        or "\\" in filename
    ):
        raise HTTPException(status_code=400, detail="Carica un file Markdown con nome semplice")
    contents = await file.read(MAX_ARCHIVE_FILE_SIZE + 1)
    if len(contents) > MAX_ARCHIVE_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Il file Markdown supera il limite di 50 MiB")
    try:
        contents.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="Il file Markdown non è UTF-8") from exc

    directory = f"import_{uuid.uuid4().hex[:12]}"
    target_directory = os.path.join(DATA_DIR, "questions", directory)
    os.makedirs(target_directory, exist_ok=False)
    target_path = os.path.join(target_directory, filename)
    with open(target_path, "xb") as target:
        target.write(contents)
    return {"file": f"{directory}/{filename}"}

@router.post("/export-package")
def export_questions_package(req: PackageExportRequest):
    package, warnings = _build_questions_package(req)
    title = req.config.exam.name or "omrexams"
    filename = re.sub(r"[^A-Za-z0-9._-]+", "-", title).strip(".-_")[:80] or "omrexams"
    download_name = f"{filename}-package.zip"
    return StreamingResponse(
        _stream_package(package),
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{download_name}"; '
                f"filename*=UTF-8''{quote(download_name)}"
            ),
            "X-Package-Format": PACKAGE_FORMAT,
            "X-Package-Format-Version": str(PACKAGE_FORMAT_VERSION),
            "X-Package-Warning-Count": str(len(warnings)),
        },
    )

MAX_EDITOR_IMAGE_BYTES = 10 * 1024 * 1024
MAX_EDITOR_IMAGE_PIXELS = 20_000_000


@router.post("/upload/image")
def upload_image(file: UploadFile = File(...), folder: str = ""):
    data = file.file.read(MAX_EDITOR_IMAGE_BYTES + 1)
    if len(data) > MAX_EDITOR_IMAGE_BYTES:
        raise HTTPException(413, "L'immagine deve essere al massimo di 10 MB.")
    is_pdf = data.startswith(b"%PDF-")
    if not is_pdf and not data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise HTTPException(400, "Sono ammesse solo immagini PNG, JPEG e PDF.")
    try:
        if is_pdf:
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted:
                raise HTTPException(400, "I PDF protetti da password non sono supportati.")
            if not reader.pages:
                raise HTTPException(400, "Il PDF non contiene pagine.")
            page = reader.pages[0]
            unit = float(page.get("/UserUnit", 1))
            for bounds in (page.mediabox, page.cropbox):
                width, height = float(bounds.width) * unit, float(bounds.height) * unit
                if not all(math.isfinite(value) and value > 0 for value in (unit, width, height)):
                    raise HTTPException(400, "Dimensioni della pagina PDF non valide.")
                if max(width, height) > 14400 or width * height * (96 / 72) ** 2 > MAX_EDITOR_IMAGE_PIXELS:
                    raise HTTPException(413, "La prima pagina del PDF e' troppo grande.")
            writer = PdfWriter()
            writer.add_page(page)
            output = io.BytesIO()
            writer.write(output)
            data = output.getvalue()
        else:
            with Image.ping(blob=data) as probe:
                if probe.width * probe.height > MAX_EDITOR_IMAGE_PIXELS:
                    raise HTTPException(413, "L'immagine supera il limite di 20 megapixel.")
        with Image() as image:
            image.options["pdf:use-cropbox"] = "true"
            image.read(blob=data, resolution=96)
            image.auto_orient()
            image.format = "png"
            preview = image.make_blob()
            width, height = image.width, image.height
    except (PdfReadError, WandException, ValueError) as exc:
        raise HTTPException(400, "Immagine o PDF non valido o non leggibile.") from exc
    if max(len(preview), len(data)) > MAX_EDITOR_IMAGE_BYTES:
        raise HTTPException(413, "L'immagine decodificata supera 10 MB; riduci le dimensioni.")
    if folder:
        clean_folder = _exam_folder(folder)
        if clean_folder in {"questions", "students", "backup", "configs", "scans", "sorted", "corrected"}:
            raise HTTPException(400, "Nome dell'esame riservato.")
        images_dir = os.path.join(_configuration_working_dir(clean_folder), "config", "assets")
    else:
        images_dir = os.path.join(DATA_DIR, "questions", "editor-images")
    if os.path.commonpath([os.path.realpath(DATA_DIR), os.path.realpath(images_dir)]) != os.path.realpath(DATA_DIR):
        raise HTTPException(400, "La directory delle immagini non e' valida.")
    os.makedirs(images_dir, exist_ok=True)
    filename = uuid.uuid4().hex + (".pdf" if is_pdf else ".png")
    preview_name = filename + ".png" if is_pdf else filename
    created = []
    try:
        for name, content in [(preview_name, preview)] + ([(filename, data)] if is_pdf else []):
            descriptor, temporary = tempfile.mkstemp(dir=images_dir, prefix=".upload-")
            try:
                with os.fdopen(descriptor, "wb") as output:
                    output.write(content)
                target = os.path.join(images_dir, name)
                os.replace(temporary, target)
                created.append(target)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
    except OSError as exc:
        for target in created:
            os.unlink(target)
        raise HTTPException(500, "Impossibile salvare l'immagine.") from exc
    relative = os.path.relpath(images_dir, DATA_DIR).replace(os.sep, "/")
    return {
        "path": relative + "/" + filename,
        "preview_url": "/api/data/" + quote(relative + "/" + preview_name, safe="/"),
        "width": width,
        "height": height,
    }


@router.post("/upload/question")
async def upload_question(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith('.md') or os.path.basename(file.filename) != file.filename:
        raise HTTPException(400, "Solo file markdown ammessi")
    questions_dir = os.path.join(DATA_DIR, "questions")
    os.makedirs(questions_dir, exist_ok=True)
    file_path = os.path.join(questions_dir, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return {"filename": file.filename}

@router.post("/upload/student")
async def upload_student(file: UploadFile = File(...)):
    if not (file.filename.endswith('.xls') or file.filename.endswith('.xlsx')):
        raise HTTPException(400, "Solo file excel ammessi")
    students_dir = os.path.join(DATA_DIR, "students")
    os.makedirs(students_dir, exist_ok=True)
    file_path = os.path.join(students_dir, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return {"filename": file.filename}

@router.post("/questions/save")
def save_question(req: QuestionSaveRequest):
    questions_dir = os.path.join(DATA_DIR, "questions")
    os.makedirs(questions_dir, exist_ok=True)
    file_path = _resolve_question_file(req.filename, create_parent=True)
    mode = 'a' if req.append and os.path.exists(file_path) else 'w'
    with open(file_path, mode, encoding='utf-8') as f:
        # Ensure an empty line before starting to add (if the file exists and is not empty)
        if mode == 'a' and os.path.getsize(file_path) > 0 and not req.content.startswith('\n'):
            f.write('\n')
        f.write(req.content)
    return {"status": "success", "filename": req.filename}

@router.get("/questions/read")
def read_question(filename: str):
    file_path = _resolve_question_file(filename)
    if not os.path.exists(file_path):
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="File not found")
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    return {"status": "success", "filename": filename, "content": content}

@router.post("/questions/update-corrected")
def update_corrected_endpoint(req: UpdateCorrectedRequest):
    try:
        from omrexams.update_corrected import UpdateCorrected
        # question_files are relative to DATA_DIR, like "questions/filename.md"
        # datafile is relative to DATA_DIR, like "exam.json"
        # wait, req.question_files might just be filenames if we assume they're all in questions/
        # let's assume they are filenames and we prepend "questions/"
        q_files = []
        for qf in req.question_files:
            q_files.append(os.path.join(DATA_DIR, "questions", qf))
        
        data_file = os.path.join(DATA_DIR, req.datafile)
        
        updater = UpdateCorrected(q_files, data_file)
        updater.process(dry_run=False)
        return {"status": "success"}
    except Exception as e:
        import logging
        logging.getLogger("omrexams").error(f"Error updating corrected exams: {e}")
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail=str(e))


def run_generate_task(task_id: str, req: GenerateRequest, manager=task_manager):
    try:
        if req.student_filter and (req.is_anonymous or not req.selected_student_file):
            raise ValueError("Il filtro Excel richiede un file studenti selezionato.")

        config_dict = req.config.model_dump(by_alias=True, exclude_none=True)
        validate_profiles(config_dict)
        if config_dict.get("profiles") and req.dyslexia_count is not None:
            raise ValueError("Con i profili, la dislessia si configura per profilo, non per le prime N righe")
        config_dict = _normalize_imported_config_assets(config_dict)
        config_dict = _include_question_symbol_packages(config_dict)
        config_dict['basedir'] = DATA_DIR

        import re
        exam_name = req.config.exam.name or "Esame_Generato"
        safe_name = re.sub(r'[<>:"/\\|?*]', '', exam_name).strip()
        working_dir = os.path.join(DATA_DIR, safe_name)
        
        # Builds the student list: list of tuples (freshman number, fullname) as the core expects
        student_list = []
        if not req.is_anonymous and req.selected_student_file:
            excel_path = _student_file(req.selected_student_file)
            df, first_data_row = read_student_dataframe(
                excel_path, config_dict.get("excel", {}).get("data_marker")
            )
                
            df.columns = [str(c).lower().strip() for c in df.columns]
            fields = config_dict['excel']['fields']
            name_col = str(fields.get('name', 'name')).lower().strip()
            surname_col = str(fields.get('surname', 'surname')).lower().strip()
            id_col = str(fields.get('id', 'id')).lower().strip()
            
            missing_cols = []
            if name_col not in df.columns:
                missing_cols.append(f"Nome ({name_col})")
            if surname_col not in df.columns:
                missing_cols.append(f"Cognome ({surname_col})")
            if id_col not in df.columns:
                missing_cols.append(f"Matricola ({id_col})")
            
            if missing_cols:
                raise Exception(f"Errore: Colonne non trovate nel file Excel: {', '.join(missing_cols)}. Colonne rilevate: {', '.join(df.columns)}")

            if req.student_filter:
                df = _filter_student_dataframe(df, req.student_filter)

            profiles = select_student_profiles(df, config_dict, first_data_row=first_data_row)
            for (idx, row), profile in zip(df.iterrows(), profiles):
                fullname = f"{row[name_col]} {row[surname_col]}"
                matricola = str(row[id_col])
                student = (matricola, fullname)
                student_list.append((*student, profile) if profile is not None else student)
        else:
            count = req.num_anonymous_exams or 1
            for i in range(count):
                student_list.append((str(i+1), "Anonimo"))

        # Validate all template assets before touching previous generation outputs.
        _prepare_template_assets(
            config_dict, f"{safe_name}/config", DATA_DIR,
        )

        os.makedirs(working_dir, exist_ok=True)
        os.makedirs(os.path.join(working_dir, "scans"), exist_ok=True)
        if req.save_config:
            config_dict = _save_modular_configuration(
                config_dict, os.path.join(working_dir, "config"),
            )

        if req.clean_working_dir:
            for filename in generation_output_files(working_dir, req.output_prefix):
                os.unlink(os.path.join(working_dir, filename))

        questions_dir = os.path.join(DATA_DIR, "questions")
        
        try:
            exam_date = dt.strptime(req.date, "%Y-%m-%d")
        except ValueError:
            exam_date = dt.now()

        generator = Generate(
            config=config_dict,
            questions=questions_dir,
            output_prefix=os.path.join(working_dir, req.output_prefix),
            paper="A4",
            students=student_list,
            exam_date=exam_date,
            seed=req.seed,
            split=req.split,
            folded=req.folded,
            rotated=req.rotated,
            dyslexia_count=req.dyslexia_count,
            progress_callback=ProgressCallback(task_id, manager),
            warning_callback=WarningCallback(task_id, manager),
            check_overfull=req.check_overfull,
        )
        
        generator.process()
        
        from services.backup import backup_exam_json
        backup_exam_json(os.path.join(working_dir, f"{req.output_prefix}.json"))

        if (req.config.paper or "A4").upper() == "A3":
            import math
            from services.booklet import create_booklet

            if req.split:
                num_chunks = math.ceil(len(student_list) / req.split)
                digits = max(1, len(str(num_chunks)))
                filenames = [
                    f"{req.output_prefix}-{index:0{digits}d}.pdf"
                    for index in range(1, num_chunks + 1)
                ]
            else:
                filenames = [f"{req.output_prefix}.pdf"]
            for filename in filenames:
                create_booklet(
                    os.path.join(working_dir, filename),
                    lambda current, total, message: manager.update_task(task_id, current, total, message),
                )
        
        manager.complete_task(task_id)

    except Exception as e:
        import traceback
        traceback.print_exc()
        manager.fail_task(task_id, str(e))

@router.post("/start")
def start_generation(req: GenerateRequest, background_tasks: BackgroundTasks):
    from services.generation_tasks import generation_tasks

    import re
    exam_name = req.config.exam.name or "Esame_Generato"
    safe_name = re.sub(r'[<>:"/\\|?*]', '', exam_name).strip()
    
    task_id = generation_tasks.reserve(safe_name, req.output_prefix, DATA_DIR)
    background_tasks.add_task(generation_tasks.run, task_id, req)
    return {"task_id": task_id, "data_dir": DATA_DIR, "working_dir": safe_name}


@router.get("/active")
def active_generation():
    from services.generation_tasks import generation_tasks

    return generation_tasks.active()


@router.post("/{task_id}/cancel")
def cancel_generation(task_id: str):
    from services.generation_tasks import generation_tasks

    return generation_tasks.cancel(task_id)


@router.post("/test-layout")
async def test_layout(req: GenerateRequest):
    import asyncio
    try:
        config_dict = req.config.model_dump(by_alias=True, exclude_none=True)
        config_dict = _normalize_imported_config_assets(config_dict)
        config_dict = _include_question_symbol_packages(config_dict)
        config_dict['basedir'] = DATA_DIR
        questions_dir = os.path.join(DATA_DIR, "questions")
        
        tmp_dir = os.path.join(DATA_DIR, "tmp")
        os.makedirs(tmp_dir, exist_ok=True)
        output_prefix = os.path.join(tmp_dir, req.output_prefix)
        warnings = []
        
        def run_test():
            generator = Generate(
                config=config_dict,
                questions=questions_dir,
                output_prefix=output_prefix,
                test=True,
                warning_callback=warnings.append,
                check_overfull=req.check_overfull,
            )
            generator.process()
            
        await asyncio.to_thread(run_test)
        
        # Return a cache-busting timestamp to avoid caching issues with the PDF
        import time
        timestamp = int(time.time())
        return {"pdf_url": f"/api/data/tmp/{req.output_prefix}.pdf?t={timestamp}", "warnings": warnings}
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
