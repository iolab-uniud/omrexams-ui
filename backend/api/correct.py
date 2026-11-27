import os
import glob
import json
import logging
import shutil
import signal
import subprocess
import sys
import tempfile
from threading import Lock

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from schemas.correct import CorrectRequest
from api.sse import task_manager
from state.manager import TaskCancelled

router = APIRouter()

DATA_DIR = os.environ.get("DATA_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data")))

jobs_lock = Lock()
processes = {}
logger = logging.getLogger("omrexams")


def stop_process(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run_worker(task_id, staging, sorted_dir, staged_data, produce_pdf):
    read_fd, write_fd = os.pipe()
    process = None
    try:
        with jobs_lock:
            task_manager.check_cancelled(task_id)
            process = subprocess.Popen(
                [sys.executable, "-m", "services.correction_worker", str(write_fd)],
                stdin=subprocess.PIPE, pass_fds=(write_fd,), start_new_session=True,
            )
            processes[task_id] = process
        os.close(write_fd)
        write_fd = None
        try:
            with process.stdin as inputs:
                inputs.write(json.dumps([staging, sorted_dir, staged_data, produce_pdf]).encode())
        except BrokenPipeError:
            task_manager.check_cancelled(task_id)
            raise
        outcome = {}
        with os.fdopen(read_fd, encoding="utf-8") as events:
            read_fd = None
            for line in events:
                event = json.loads(line)
                if "current" in event:
                    with jobs_lock:
                        if not task_manager.get_task(task_id).get("cancel_requested"):
                            task_manager.update_task(task_id, event["current"], event["total"], event["message"])
                else:
                    outcome = event
        returncode = process.wait()
        task_manager.check_cancelled(task_id)
        if returncode or "result" not in outcome:
            raise RuntimeError(outcome.get("error") or f"Correzione terminata senza risultati (codice {returncode}).")
        return outcome["result"]
    finally:
        if read_fd is not None:
            os.close(read_fd)
        if write_fd is not None:
            os.close(write_fd)
        with jobs_lock:
            processes.pop(task_id, None)
            if process is not None and process.poll() is None:
                stop_process(process)
        if process is not None:
            process.wait()

def run_correct_task(task_id: str, req: CorrectRequest):
    try:
        task_manager.check_cancelled(task_id)
        task_manager.update_task(task_id, 0, 100, 'Inizializzazione correzione...')
        
        work_dir = os.path.abspath(os.path.join(DATA_DIR, req.working_dir))
        sorted_dir = os.path.join(work_dir, "sorted")
        
        json_files = glob.glob(os.path.join(work_dir, "*.json"))
        if not json_files:
            raise Exception("Nessun file JSON trovato nella directory di lavoro")
        if len(json_files) > 1:
            raise Exception("Trovati multipli file JSON nella directory di lavoro")
        data_filename = json_files[0]
        
        # Determine the output file
        pdf_name = None
        if req.produce_pdf:
            pdf_name = req.pdf_filename
            if not pdf_name or os.path.basename(pdf_name) != pdf_name or pdf_name in (".", ".."):
                raise ValueError("Nome del PDF di correzione non valido.")
            if not pdf_name.endswith('.pdf'):
                pdf_name += '.pdf'
        with tempfile.TemporaryDirectory(prefix=".correction-", dir=work_dir) as staging:
            staged_data = os.path.join(staging, "exam.json")
            original_stat = os.stat(data_filename)
            shutil.copy2(data_filename, staged_data)
            result = run_worker(task_id, staging, sorted_dir, staged_data, pdf_name is not None)
            with jobs_lock:
                task_manager.check_cancelled(task_id)
                current_stat = os.stat(data_filename)
                if (original_stat.st_ino, original_stat.st_mtime_ns, original_stat.st_size) != (
                    current_stat.st_ino, current_stat.st_mtime_ns, current_stat.st_size
                ):
                    raise RuntimeError("Il database dell'esame è cambiato durante la correzione.")
                if pdf_name:
                    corrected_dir = os.path.join(work_dir, "corrected")
                    sidecar = os.path.join(corrected_dir, "sidecar")
                    os.makedirs(sidecar, exist_ok=True)
                    os.replace(os.path.join(staging, "sidecar", "correction.pdf.json"), os.path.join(sidecar, pdf_name + ".json"))
                    os.replace(os.path.join(staging, "correction.pdf"), os.path.join(corrected_dir, pdf_name))
                os.replace(staged_data, data_filename)
                task_manager.complete_task(task_id, result)
    except TaskCancelled:
        task_manager.get_task(task_id).update(
            status="Cancelled", completed=True,
            message="Correzione interrotta. I risultati precedenti sono stati conservati.",
        )
    except Exception as e:
        logger.exception("Errore nella correzione automatica")
        task_manager.fail_task(task_id, str(e))

@router.get("/status")
def get_status(folder: str = Query(None)):
    if not folder:
        return {}
        
    work_dir = os.path.join(DATA_DIR, folder)
    sorted_dir = os.path.join(work_dir, "sorted")
    corrected_dir = os.path.join(work_dir, "corrected")
    
    if not os.path.exists(sorted_dir):
        os.makedirs(sorted_dir)
        
    sorted_files = glob.glob(os.path.join(sorted_dir, "*.png"))
    data_files = [os.path.basename(f) for f in glob.glob(os.path.join(work_dir, "*.json"))]
    if not os.path.exists(corrected_dir):
        os.makedirs(corrected_dir)
    pdf_files = [os.path.basename(f) for f in glob.glob(os.path.join(corrected_dir, "*.pdf"))]
    
    all_files = []
    if os.path.exists(work_dir):
        all_files = [f for f in os.listdir(work_dir) if os.path.isfile(os.path.join(work_dir, f))]
    
    return {
        "has_datafile": len(data_files) > 0,
        "has_sorted_scans": len(sorted_files) > 0,
        "data_files": data_files,
        "pdf_files": pdf_files,
        "all_files": all_files,
        "active_correction": next((
            {"task_id": task_id, "cancel_requested": task.get("cancel_requested", False)}
            for task_id, task in list(task_manager.tasks.items())
            if task.get("kind") == "correct" and task.get("working_dir") == os.path.realpath(work_dir)
            and not task["completed"]
        ), None),
    }

@router.post("/start")
async def start_correct(req: CorrectRequest, background_tasks: BackgroundTasks):
    with jobs_lock:
        directory = os.path.realpath(os.path.join(DATA_DIR, req.working_dir))
        if any(
            task.get("kind") == "correct" and task.get("working_dir") == directory and not task["completed"]
            for task in list(task_manager.tasks.values())
        ):
            raise HTTPException(status_code=409, detail="Correzione già in corso per questa cartella.")
        task_id = task_manager.create_task()
        task_manager.get_task(task_id).update(kind="correct", working_dir=directory)
    background_tasks.add_task(run_correct_task, task_id, req)
    return {"task_id": task_id}


@router.post("/{task_id}/cancel")
def cancel_correction(task_id: str):
    with jobs_lock:
        task = task_manager.get_task(task_id)
        if not task or task.get("kind") != "correct":
            raise HTTPException(status_code=404, detail="Correzione non trovata.")
        cancelled = task_manager.request_cancel(task_id)
        if cancelled:
            task.update(status="Cancelling", message="Interruzione della correzione...")
            process = processes.get(task_id)
            if process is not None:
                stop_process(process)
        return {"cancelled": cancelled}
