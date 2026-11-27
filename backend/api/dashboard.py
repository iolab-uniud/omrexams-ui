import glob
import logging
import os
import re
import shutil
import stat
import tempfile
import time
import zipfile
from urllib.parse import quote

import pandas as pd
from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import StreamingResponse
from omrexams.qr_validation import _signature
from pydantic import BaseModel
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from schemas.dashboard import DashboardStatus
from services.generation_markers import interrupted_files
from state.manager import TaskCancelled, task_manager

router = APIRouter()

# In local development: we dynamically calculate the "data" folder located
# two levels above this file (backend/api/dashboard.py -> ../../data)
DEFAULT_DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))

# In Docker: This is automatically set by docker-compose.yaml via env
DATA_DIR = os.environ.get("DATA_DIR", DEFAULT_DATA_DIR)

class BookletRequest(BaseModel):
    folder: str
    filename: str


class DistributionRequest(BaseModel):
    folder: str
    filename: str
    half_row: int = 6
    paper: str = "A3"


class QRValidationRequest(BaseModel):
    folder: str
    filename: str


def _pdf_paper_format(path):
    try:
        with open(path, "rb") as source:
            reader = PdfReader(source)
            if not reader.pages:
                return None
            page = reader.pages[0]
            dimensions = sorted((float(page.mediabox.width), float(page.mediabox.height)))
            for name, expected in (("A3", (841.89, 1190.55)), ("A4", (595.28, 841.89))):
                if all(abs(actual - target) <= 3 for actual, target in zip(dimensions, expected)):
                    return name
            return None
    except (OSError, PdfReadError, ValueError) as exc:
        logging.getLogger("omrexams").warning("Impossibile leggere il formato del PDF %s: %s", path, exc)
        return None


@router.get("/generated-pdfs")
def get_generated_pdfs():
    reserved_dirs = {"questions", "students", "backup", "configs", "scans", "sorted", "corrected", "tmp", "images"}
    pdfs = []

    def collect(folder, entries, interrupted):
        for entry in entries:
            if entry.is_file(follow_symlinks=False) and entry.name.lower().endswith(".pdf"):
                pdfs.append({
                    "folder": folder, "filename": entry.name, "interrupted": entry.name in interrupted,
                    "paper_format": _pdf_paper_format(entry.path),
                })

    root_interrupted = interrupted_files(DATA_DIR)
    with os.scandir(DATA_DIR) as entries:
        for entry in entries:
            if entry.is_file(follow_symlinks=False) and entry.name.lower().endswith(".pdf"):
                collect("", [entry], root_interrupted)
            elif entry.name not in reserved_dirs and entry.is_dir(follow_symlinks=False):
                interrupted = interrupted_files(entry.path)
                with os.scandir(entry.path) as files:
                    collect(entry.name, files, interrupted)

    pdfs.sort(key=lambda pdf: (pdf["folder"].casefold(), pdf["filename"].casefold()))
    return {"pdfs": pdfs}


def _find_generated_pdf(folder, filename):
    pdf = next(
        (item for item in get_generated_pdfs()["pdfs"]
         if item["folder"] == folder and item["filename"] == filename),
        None,
    )
    if pdf is None:
        raise HTTPException(status_code=404, detail="PDF di esame non trovato.")
    if pdf["interrupted"]:
        raise HTTPException(status_code=400, detail="Il PDF proviene da una generazione interrotta e potrebbe essere incompleto.")
    return pdf


def task_progress(task_id):
    def progress(current, total, message):
        task_manager.check_cancelled(task_id)
        task_manager.update_task(task_id, current, total, message)
    return progress


def cancel_dashboard_task(task_id, kind):
    task = task_manager.get_task(task_id)
    if not task or task.get("kind") != kind:
        raise HTTPException(status_code=404, detail="Operazione non trovata.")
    return {"cancelled": task_manager.request_cancel(task_id)}


def finish_interrupted(task_id):
    task_manager.get_task(task_id).update(
        status="Cancelled", completed=True, message="Operazione interrotta dall'utente."
    )


def run_booklet_task(task_id, source_path, folder):
    import logging

    try:
        from services.booklet import create_booklet

        task_manager.check_cancelled(task_id)
        filename = create_booklet(source_path, task_progress(task_id))
        task_manager.complete_task(task_id, {"folder": folder, "filename": filename})
    except TaskCancelled:
        finish_interrupted(task_id)
    except Exception as exc:
        logging.getLogger("omrexams").exception("Errore nella preparazione del libretto A3")
        task_manager.fail_task(task_id, str(exc))


@router.post("/booklet")
def start_booklet(request: BookletRequest, background_tasks: BackgroundTasks):
    _find_generated_pdf(request.folder, request.filename)
    source_path = os.path.join(DATA_DIR, request.folder, request.filename)
    task_id = task_manager.create_task()
    task_manager.get_task(task_id)["kind"] = "booklet"
    background_tasks.add_task(run_booklet_task, task_id, source_path, request.folder)
    return {"task_id": task_id}


@router.get("/booklet/{task_id}")
def booklet_status(task_id: str):
    task = task_manager.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Operazione non trovata.")
    return task


@router.post("/booklet/{task_id}/cancel")
def cancel_booklet(task_id: str):
    return cancel_dashboard_task(task_id, "booklet")


def run_distribution_task(task_id, source_path, folder, half_row, paper):
    try:
        from services.booklet import create_distribution

        task_manager.check_cancelled(task_id)
        filenames = create_distribution(source_path, half_row, paper, task_progress(task_id))
        task_manager.complete_task(task_id, {"folder": folder, "filenames": filenames})
    except TaskCancelled:
        finish_interrupted(task_id)
    except Exception as exc:
        logging.getLogger("omrexams").exception("Errore nella preparazione delle mazzette per la consegna")
        task_manager.fail_task(task_id, str(exc))


@router.post("/distribution")
def start_distribution(request: DistributionRequest, background_tasks: BackgroundTasks):
    pdf = _find_generated_pdf(request.folder, request.filename)
    if pdf["paper_format"] != "A4":
        raise HTTPException(status_code=400, detail="Il riordino per la consegna è disponibile solo per i PDF A4 originali.")
    if request.half_row < 1:
        raise HTTPException(status_code=400, detail="La numerosità per mezza fila deve essere almeno 1.")
    if request.paper not in ("A3", "A4"):
        raise HTTPException(status_code=400, detail="Formato di uscita non valido: usare A3 o A4.")
    source_path = os.path.join(DATA_DIR, request.folder, request.filename)
    task_id = task_manager.create_task()
    task_manager.get_task(task_id)["kind"] = "distribution"
    background_tasks.add_task(
        run_distribution_task, task_id, source_path, request.folder, request.half_row, request.paper,
    )
    return {"task_id": task_id}


@router.get("/distribution/{task_id}")
def distribution_status(task_id: str):
    task = task_manager.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Operazione non trovata.")
    return task


@router.post("/distribution/{task_id}/cancel")
def cancel_distribution(task_id: str):
    return cancel_dashboard_task(task_id, "distribution")


@router.get("/distribution-zip")
def download_distribution_zip(folder: str, filename: str):
    new_pattern = re.compile(r"^(\d+)-(.+-consegna[1-9]\d*-A[34])(-v[1-9]\d*)?\.pdf$", re.IGNORECASE)
    old_pattern = re.compile(r"^(.+-consegna[1-9]\d*-A[34])-(\d+)(-\d+)?\.pdf$", re.IGNORECASE)

    def parse(name):
        if match := new_pattern.fullmatch(name):
            index, prefix, variant = match.groups()
            return "new", prefix, int(index), variant
        if match := old_pattern.fullmatch(name):
            prefix, index, variant = match.groups()
            return "old", prefix, int(index), variant
        return None

    matched = parse(filename)
    if not matched:
        raise HTTPException(status_code=400, detail="Nome della mazzetta non valido.")

    pdfs = get_generated_pdfs()["pdfs"]
    if not any(pdf["folder"] == folder and pdf["filename"] == filename for pdf in pdfs):
        raise HTTPException(status_code=404, detail="Mazzetta non trovata.")
    scheme, prefix, _, variant = matched
    members = []
    for pdf in pdfs:
        candidate = parse(pdf["filename"])
        if pdf["folder"] == folder and candidate and (candidate[0], candidate[1], candidate[3]) == (scheme, prefix, variant):
            if pdf["interrupted"]:
                raise HTTPException(status_code=400, detail="Una mazzetta proviene da una generazione interrotta.")
            members.append((candidate[2], pdf["filename"]))
    members.sort()
    if [index for index, _ in members] != list(range(1, len(members) + 1)):
        raise HTTPException(status_code=400, detail="La serie di mazzette è incompleta o contiene numeri duplicati.")

    package = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024, mode="w+b")
    try:
        with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_STORED) as archive:
            for _, name in members:
                path = os.path.join(DATA_DIR, folder, name)
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                with os.fdopen(fd, "rb") as source:
                    initial_stat = os.fstat(source.fileno())
                    if not stat.S_ISREG(initial_stat.st_mode):
                        raise ValueError(f"Il file {name} non è regolare.")
                    modified = time.localtime(initial_stat.st_mtime)[:6]
                    if modified[0] < 1980:
                        modified = (1980, 1, 1, 0, 0, 0)
                    elif modified[0] > 2107:
                        modified = (2107, 12, 31, 23, 59, 58)
                    info = zipfile.ZipInfo(name, modified)
                    info.file_size = initial_stat.st_size
                    with archive.open(info, "w") as target:
                        shutil.copyfileobj(source, target, 64 * 1024)
                    if (_signature(initial_stat) != _signature(os.fstat(source.fileno()))
                            or _signature(initial_stat) != _signature(os.stat(path, follow_symlinks=False))):
                        raise ValueError(f"Il file {name} è cambiato durante la preparazione dello ZIP.")
        package.seek(0)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        package.close()
        logging.getLogger("omrexams").warning("Impossibile preparare lo ZIP delle mazzette: %s", exc)
        raise HTTPException(status_code=409, detail=f"Impossibile preparare lo ZIP: {exc}") from exc
    except BaseException:
        package.close()
        raise

    def stream():
        try:
            while chunk := package.read(64 * 1024):
                yield chunk
        finally:
            package.close()

    download_name = f"{prefix}{variant or ''}.zip"
    return StreamingResponse(
        stream(),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(download_name, safe='')}"},
    )


def run_qr_validation_task(task_id, source_path):
    try:
        from omrexams.qr_validation import validate_exam_qrs

        task_manager.check_cancelled(task_id)
        result = validate_exam_qrs(source_path, task_progress(task_id))
        task_manager.complete_task(task_id, result)
    except TaskCancelled:
        finish_interrupted(task_id)
    except Exception as exc:
        logging.getLogger("omrexams").exception("Errore nella verifica dei QR e delle chiavi di correzione")
        task_manager.fail_task(task_id, str(exc))


@router.post("/validate-qrs")
def start_qr_validation(request: QRValidationRequest, background_tasks: BackgroundTasks):
    from omrexams.qr_validation import generation_json_path

    pdf = _find_generated_pdf(request.folder, request.filename)
    if pdf["paper_format"] != "A4":
        raise HTTPException(status_code=400, detail="La verifica è disponibile solo per i PDF A4 originali.")
    source_path = os.path.join(DATA_DIR, request.folder, request.filename)
    try:
        generation_json_path(source_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    task_id = task_manager.create_task()
    task_manager.get_task(task_id)["kind"] = "qr-validation"
    background_tasks.add_task(run_qr_validation_task, task_id, source_path)
    return {"task_id": task_id}


@router.get("/validate-qrs/{task_id}")
def qr_validation_status(task_id: str):
    task = task_manager.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Verifica non trovata.")
    return task


@router.post("/validate-qrs/{task_id}/cancel")
def cancel_qr_validation(task_id: str):
    return cancel_dashboard_task(task_id, "qr-validation")


@router.get("/status", response_model=DashboardStatus)
def get_status():
    config_path = os.path.join(DATA_DIR, "config.yaml")
    questions_dir = os.path.join(DATA_DIR, "questions")
    students_dir = os.path.join(DATA_DIR, "students")

    config_loaded = os.path.exists(config_path)
    
    questions_present = False
    if os.path.isdir(questions_dir):
        # We look for markdown files in the questions folder
        md_files = glob.glob(os.path.join(questions_dir, "**", "*.md"), recursive=True)
        questions_present = len(md_files) > 0
        
    students_present = False
    if os.path.isdir(students_dir):
        # We are looking for excel files in the students folder
        excel_files = glob.glob(os.path.join(students_dir, "*.xls*"))
        students_present = len(excel_files) > 0

    return DashboardStatus(
        config_loaded=config_loaded,
        config_path=config_path if config_loaded else None,
        questions_present=questions_present,
        students_present=students_present
    )

@router.get("/preview_excel")
def preview_excel(filename: str, folder: str = None, headerRows: int = 1, indexCols: int = 0, centerHeaders: bool = False):
    if folder:
        file_path = os.path.join(DATA_DIR, folder, filename)
    else:
        file_path = os.path.join(DATA_DIR, filename)
        
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File non trovato")
    
    try:
        # Load the excel file. If headerRows > 1, pass a list to header to create a MultiIndex
        header_arg = list(range(headerRows)) if headerRows > 1 else 0
        index_arg = list(range(indexCols)) if indexCols > 0 else None
        
        df = pd.read_excel(file_path, header=header_arg, index_col=index_arg)
        
        # Take only the first 10 rows for preview
        df = df.head(10)
        
        # Cleaning up "Unnamed: " columns
        if isinstance(df.columns, pd.MultiIndex):
            def clean_col(c):
                return tuple("" if str(x).startswith("Unnamed:") else x for x in c)
            df.columns = pd.MultiIndex.from_tuples([clean_col(c) for c in df.columns])
        else:
            df.columns = ["" if str(x).startswith("Unnamed:") else x for x in df.columns]
            
        # Cleaning up index names if present and Unnamed
        if df.index.names:
            df.index.names = ["" if str(x).startswith("Unnamed:") else x for x in df.index.names]
        
        # Generate HTML
        # Using standard pandas styling to HTML, empty na_rep
        html_str = df.to_html(classes="w-full text-sm text-left table-auto", border=0, justify="center" if centerHeaders else "left", na_rep="")
        
        return {"html": html_str}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Errore nella lettura del file: {str(e)}")