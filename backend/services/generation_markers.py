import hashlib
import json
import os
import tempfile


MARKER_START = ".omrexams-interrotto-"
MARKER_END = ".json"


def is_marker_filename(name):
    return name.startswith(MARKER_START) and name.endswith(MARKER_END)


def generation_directory(data_dir, folder):
    root = os.path.realpath(data_dir)
    if not folder or folder in (".", "..") or os.path.basename(folder) != folder:
        raise ValueError("Nome della cartella dell'esame non valido.")
    directory = os.path.join(root, folder)
    if os.path.islink(directory) or os.path.commonpath((root, os.path.realpath(directory))) != root:
        raise ValueError("Cartella dell'esame non valida.")
    return directory


def validate_output_prefix(prefix):
    if not prefix or prefix in (".", "..") or "/" in prefix or "\\" in prefix:
        raise ValueError("Il prefisso di output deve essere un nome di file, senza cartelle.")


def _marker_path(directory, prefix):
    digest = hashlib.sha256(prefix.encode("utf-8")).hexdigest()
    return os.path.join(directory, f"{MARKER_START}{digest}{MARKER_END}")


def _matches_prefix(filename, prefix):
    if not filename.lower().endswith(".pdf"):
        return False
    stem = filename[:-4]
    if stem == prefix:
        return True
    if not stem.startswith(f"{prefix}-"):
        return False
    suffix = stem[len(prefix) + 1:]
    return bool(suffix) and suffix.isascii() and suffix.isdecimal()

def generation_output_files(directory, prefix):
    validate_output_prefix(prefix)
    with os.scandir(directory) as entries:
        return sorted(
            entry.name for entry in entries
            if entry.is_file(follow_symlinks=False) and (
                entry.name == f"{prefix}.json"
                or _matches_prefix(entry.name, prefix)
                or (
                    entry.name.endswith("-libretto-A3.pdf")
                    and _matches_prefix(entry.name[:-len("-libretto-A3.pdf")] + ".pdf", prefix)
                )
            )
        )


def _read_marker(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, encoding="utf-8") as file:
        marker = json.load(file)
    if (
        not isinstance(marker, dict)
        or marker.get("status") != "interrupted"
        or not isinstance(marker.get("output_prefix"), str)
        or not isinstance(marker.get("files"), list)
        or any(
            not isinstance(name, str) or not _matches_prefix(name, marker["output_prefix"])
            for name in marker["files"]
        )
    ):
        raise ValueError(f"Marcatore di generazione interrotta non valido: {path}")
    validate_output_prefix(marker["output_prefix"])
    if os.path.basename(path) != os.path.basename(_marker_path(os.path.dirname(path), marker["output_prefix"])):
        raise ValueError(f"Marcatore di generazione interrotta non valido: {path}")
    return marker


def _write_marker(path, marker):
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=os.path.dirname(path), delete=False
        ) as file:
            temp_path = file.name
            json.dump(marker, file, ensure_ascii=False, indent=2)
            file.write("\n")
        os.replace(temp_path, path)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)


def mark_interrupted(directory, prefix, include_existing=True):
    validate_output_prefix(prefix)
    os.makedirs(directory, exist_ok=True)
    path = _marker_path(directory, prefix)
    files = set(_read_marker(path)["files"]) if os.path.exists(path) else set()
    if include_existing:
        with os.scandir(directory) as entries:
            files.update(
                entry.name for entry in entries
                if entry.is_file(follow_symlinks=False) and _matches_prefix(entry.name, prefix)
            )
    _write_marker(path, {"status": "interrupted", "output_prefix": prefix, "files": sorted(files)})


def interrupted_files(directory):
    files = set()
    with os.scandir(directory) as entries:
        for entry in entries:
            if is_marker_filename(entry.name):
                if not entry.is_file(follow_symlinks=False):
                    raise ValueError(f"Marcatore di generazione interrotta non valido: {entry.path}")
                files.update(_read_marker(entry.path)["files"])
    return files


def _fingerprint(path):
    try:
        stat = os.stat(path, follow_symlinks=False)
    except FileNotFoundError:
        return None
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def snapshot_interrupted(directory, prefix):
    path = _marker_path(directory, prefix)
    if not os.path.exists(path):
        return None
    marker = _read_marker(path)
    return {name: _fingerprint(os.path.join(directory, name)) for name in marker["files"]}


def clear_regenerated(directory, prefix, before):
    if before is None:
        return
    path = _marker_path(directory, prefix)
    if not os.path.exists(path):
        return
    marker = _read_marker(path)
    remaining = []
    for name in marker["files"]:
        after = _fingerprint(os.path.join(directory, name))
        if after is not None and (name not in before or after == before[name]):
            remaining.append(name)
    if remaining:
        marker["files"] = remaining
        _write_marker(path, marker)
    else:
        os.unlink(path)
