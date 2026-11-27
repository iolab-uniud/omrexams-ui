import os
import glob
import io
import shutil
import tempfile
from pathlib import Path
from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, UploadFile, File, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from pypdf import PdfReader, PdfWriter
from omrexams.sort import Sort
from schemas.sort import SortRequest
from api import correct as correction_api
from api.sse import task_manager
from services.inspection_answers import existing_answers, inspection_students, save_answers, student_questions
from services.scan_inspection import archive_pages, list_inspection_pages
from state.manager import TaskCancelled

router = APIRouter()

DATA_DIR = os.environ.get("DATA_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data")))

class SortProgressCallback:
    def __init__(self, task_id: str):
        self.task_id = task_id

    def __call__(self, current: int, total: int, message: str):
        task_manager.update_task(self.task_id, current, total, message)

    def check_cancelled(self):
        task_manager.check_cancelled(self.task_id)

def run_sort_task(task_id: str, req: SortRequest):
    try:
        task_manager.check_cancelled(task_id)
        task_manager.update_task(task_id, 0, 100, 'Inizializzazione sort...')
        
        work_dir = inspection_work_dir(req.working_dir)
        scans_dir = os.path.join(work_dir, "scans")
        sorted_dir = os.path.join(work_dir, "sorted")
        
        if not os.path.exists(sorted_dir):
            os.makedirs(sorted_dir)

        # Recover selected pdfs
        scanned_files = [os.path.join(scans_dir, f) for f in req.selected_scans]
        scanned_files = [f for f in scanned_files if os.path.exists(f)]
        if not scanned_files:
            raise Exception("Nessun file PDF selezionato o file non trovati")
            
        json_files = glob.glob(os.path.join(work_dir, "*.json"))
        if not json_files:
            raise Exception("Nessun file JSON trovato nella directory di lavoro")
        if len(json_files) > 1:
            raise Exception("Trovati multipli file JSON nella directory di lavoro")

        if req.clean_sorted:
            archive = work_dir / "inspection"
            if archive.is_symlink() or Path(sorted_dir).is_symlink():
                raise ValueError("Impossibile svuotare cartelle di smistamento collegate simbolicamente.")
            task_manager.check_cancelled(task_id)
            if archive.exists():
                shutil.rmtree(archive)
            for f in Path(sorted_dir).glob("*.png"):
                task_manager.check_cancelled(task_id)
                f.unlink(missing_ok=True)
            
        progress_callback = SortProgressCallback(task_id)
        
        sorter = Sort(
            scanned=scanned_files,
            sorted=sorted_dir,
            doublecheck=False, # TODO: possibly make it configurable
            progress_callback=progress_callback
        )
        
        discarded_pages = sorter.sort(
            paper=req.paper.upper(), cancel_check=progress_callback.check_cancelled
        )
        if discarded_pages:
            task_manager.update_task(
                task_id, 0, len(discarded_pages), "Salvataggio delle pagine da ispezionare..."
            )
            archive_pages(work_dir, task_id, discarded_pages, progress_callback.check_cancelled)
        
        # Task completed successfully
        task_manager.complete_task(task_id, result_data={"discarded_pages": discarded_pages})
        
    except TaskCancelled:
        task_manager.get_task(task_id).update(
            status="Cancelled",
            completed=True,
            message="Smistamento interrotto. Le pagine già smistate sono state conservate.",
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        task_manager.fail_task(task_id, str(e))


@router.get("/status")
def get_status(folder: str = Query(None)):
    if not folder:
        return {}
    
    work_dir = inspection_work_dir(folder)
    scans_dir = os.path.join(work_dir, "scans")
    sorted_dir = os.path.join(work_dir, "sorted")

    if not os.path.exists(scans_dir):
        os.makedirs(scans_dir)
        
    scans_files = glob.glob(os.path.join(scans_dir, "*.pdf"))
    data_files = [os.path.basename(f) for f in glob.glob(os.path.join(work_dir, "*.json"))]
    sorted_pngs = glob.glob(os.path.join(sorted_dir, "*.png"))
    
    return {
        "has_scans": len(scans_files) > 0,
        "scans_count": len(scans_files),
        "scans_files": [os.path.basename(f) for f in scans_files],
        "data_files": data_files,
        "sorted_png_count": len(sorted_pngs),
        "inspection_pages": list_inspection_pages(work_dir) if not (work_dir / "inspection").is_symlink() else [],
        "active_task": next((
            {
                "task_id": task_id, "paper": task["paper"],
                "cancel_requested": task.get("cancel_requested", False),
            }
            for task_id, task in list(task_manager.tasks.items())
            if task.get("kind") == "sort" and task.get("working_dir") == folder
            and not task["completed"]
        ), None)
    }


def inspection_work_dir(folder):
    root = Path(DATA_DIR).resolve()
    work_dir = (root / folder).resolve()
    if work_dir == root or not work_dir.is_relative_to(root):
        raise HTTPException(status_code=404, detail="Cartella di lavoro non trovata.")
    return work_dir


@router.get("/inspection/{batch}/{number}")
def get_inspection_pdf(
    batch: UUID, number: int, folder: str, download: bool = False, half: int | None = None,
    rotate: bool = False,
):
    work_dir = inspection_work_dir(folder)
    pdf = inspection_pdf_path(work_dir, batch, number)
    if half not in (None, 0, 1):
        raise HTTPException(status_code=400, detail="Metà A3 non valida.")
    if half is not None or rotate:
        with pdf.open("rb") as source:
            page = PdfReader(source).pages[0]
            if half is not None:
                if Sort.detect_paper(page) != "A3":
                    raise HTTPException(status_code=400, detail="La pagina archiviata non è un foglio A3 intero.")
                page = Sort.split_page(page)[half]
            if rotate:
                page.rotation = (page.rotation + 180) % 360
            writer = PdfWriter()
            writer.add_page(page)
            buffer = io.BytesIO()
            writer.write(buffer)
        disposition = "attachment" if download else "inline"
        return Response(
            buffer.getvalue(), media_type="application/pdf",
            headers={"Content-Disposition": f'{disposition}; filename="pagina-da-ispezionare-{number}.pdf"'},
        )
    return FileResponse(
        pdf, media_type="application/pdf", filename=f"pagina-da-ispezionare-{number}.pdf",
        content_disposition_type="attachment" if download else "inline",
    )


def inspection_pdf_path(work_dir, batch, number):
    archive = work_dir / "inspection"
    expected = archive / str(batch) / f"{number}.pdf"
    pdf = expected.resolve()
    if pdf != expected or number < 1 or not pdf.is_file():
        raise HTTPException(status_code=404, detail="Pagina da ispezionare non trovata.")
    return pdf


@router.get("/inspection/{batch}/{number}/format")
def get_inspection_format(batch: UUID, number: int, folder: str):
    pdf = inspection_pdf_path(inspection_work_dir(folder), batch, number)
    with pdf.open("rb") as source:
        page = PdfReader(source).pages[0]
        try:
            return {"paper": Sort.detect_paper(page)}
        except ValueError:
            return {"paper": None}


class InspectionReference(BaseModel):
    student_id: str = Field(min_length=1)
    half: int | None = Field(default=None, ge=0, le=1)


class InspectionAnswers(InspectionReference):
    answers: dict[str, str]


def inspection_database(work):
    databases = list(work.glob("*.json"))
    if len(databases) != 1 or databases[0].is_symlink() or not databases[0].is_file():
        raise ValueError("La cartella di lavoro deve contenere un solo database JSON dell'esame.")
    return databases[0]


@router.get("/inspection/students")
def get_inspection_students(folder: str):
    try:
        database = inspection_database(inspection_work_dir(folder))
        return {"students": inspection_students(database)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def inspection_reference(folder, batch, number, request):
    work = inspection_work_dir(folder)
    source = inspection_pdf_path(work, batch, number)
    with source.open("rb") as stream:
        page = PdfReader(stream).pages[0]
        if (Sort.detect_paper(page) == "A3") != (request.half is not None):
            raise ValueError("Selezionare una metà soltanto per un foglio A3 intero.")
    return work, inspection_database(work)


@router.post("/inspection/{batch}/{number}/questions")
def get_inspection_questions(batch: UUID, number: int, folder: str, request: InspectionReference):
    try:
        _, database = inspection_reference(folder, batch, number, request)
        questions = student_questions(database, request.student_id)
        return {"questions": questions, "answers": existing_answers(database, batch, number, request)}
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inspection/{batch}/{number}/answers")
def submit_inspection_answers(batch: UUID, number: int, folder: str, request: InspectionAnswers):
    try:
        work, database = inspection_reference(folder, batch, number, request)
        with correction_api.jobs_lock:
            if any(
                task.get("kind") == "correct" and task.get("working_dir") == str(work)
                and not task["completed"] for task in list(task_manager.tasks.values())
            ):
                raise HTTPException(status_code=409, detail="Attendere la fine della correzione in corso.")
            questions = student_questions(database, request.student_id)
            save_answers(database, {**request.model_dump(), "batch": str(batch), "number": number}, questions)
        return {"saved": True}
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/upload")
def upload_scan(folder: str = Query(...), file: UploadFile = File(...)):
    work_dir = os.path.join(DATA_DIR, folder)
    scans_dir = os.path.join(work_dir, "scans")
    if not os.path.exists(scans_dir):
        os.makedirs(scans_dir)
        
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Il file deve essere un PDF")
        
    file_path = os.path.join(scans_dir, file.filename)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=scans_dir, prefix=".upload-", delete=False) as buffer:
            temporary = buffer.name
            shutil.copyfileobj(file.file, buffer, length=1024 * 1024)
        os.replace(temporary, file_path)
        return {"filename": file.filename, "status": "success"}
    except OSError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.remove(temporary)

@router.post("/start")
async def start_sort(req: SortRequest, background_tasks: BackgroundTasks):
    if any(
        task.get("kind") == "sort" and task.get("working_dir") == req.working_dir
        and not task["completed"]
        for task in list(task_manager.tasks.values())
    ):
        raise HTTPException(status_code=409, detail="Smistamento già in corso per questa cartella.")
    task_id = task_manager.create_task()
    task_manager.get_task(task_id).update(
        kind="sort", working_dir=req.working_dir, paper=req.paper
    )
    background_tasks.add_task(run_sort_task, task_id, req)
    return {"task_id": task_id, "data_dir": os.path.join(DATA_DIR, req.working_dir, "sorted")}


@router.post("/{task_id}/cancel")
def cancel_sort(task_id: str):
    if task_manager.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="Operazione non trovata.")
    return {"cancelled": task_manager.request_cancel(task_id)}
