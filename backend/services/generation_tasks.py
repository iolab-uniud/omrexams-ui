import json
import logging
import os
import signal
import subprocess
import sys
import threading

from fastapi import HTTPException

from services.generation_markers import (
    clear_regenerated,
    generation_directory,
    mark_interrupted,
    snapshot_interrupted,
    validate_output_prefix,
)
from state.manager import task_manager


logger = logging.getLogger("omrexams")


class GenerationTasks:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}

    def reserve(self, working_dir, output_prefix, data_dir):
        with self.lock:
            if self.jobs:
                raise HTTPException(
                    status_code=409,
                    detail="Una generazione è già in corso. Attendi che termini o interrompila.",
                )
            try:
                directory = generation_directory(data_dir, working_dir)
                validate_output_prefix(output_prefix)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            task_id = task_manager.create_task()
            self.jobs[task_id] = {
                "process": None,
                "cancelled": False,
                "working_dir": working_dir,
                "output_prefix": output_prefix,
                "directory": directory,
            }
            return task_id

    def active(self):
        with self.lock:
            for task_id, job in self.jobs.items():
                return {
                    "task_id": task_id,
                    "working_dir": job["working_dir"],
                    "output_prefix": job["output_prefix"],
                }
            return None

    def cancel(self, task_id):
        with self.lock:
            job = self.jobs.get(task_id)
            if job is None:
                if task_manager.get_task(task_id):
                    raise HTTPException(status_code=409, detail="La generazione è già terminata.")
                raise HTTPException(status_code=404, detail="Generazione non trovata.")
            if job["cancelled"]:
                return {"status": "Cancelling"}
            process = job["process"]
            if process is not None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    raise HTTPException(status_code=409, detail="La generazione è già terminata.")
            job["cancelled"] = True
            task = task_manager.get_task(task_id)
            task["status"] = "Cancelling"
            task["message"] = "Interruzione della generazione..."
            return {"status": "Cancelling"}

    def run(self, task_id, req):
        process = None
        read_fd = write_fd = None
        outcome = None
        before = None
        try:
            with self.lock:
                job = self.jobs[task_id]
                directory = job["directory"]
                prefix = job["output_prefix"]
            before = snapshot_interrupted(directory, prefix)
            read_fd, write_fd = os.pipe()
            with self.lock:
                job = self.jobs[task_id]
                if not job["cancelled"]:
                    process = subprocess.Popen(
                        [sys.executable, "-m", "services.generation_worker", str(write_fd)],
                        stdin=subprocess.PIPE,
                        pass_fds=(write_fd,),
                        start_new_session=True,
                    )
                    job["process"] = process
            os.close(write_fd)
            write_fd = None
            if process is not None:
                try:
                    process.stdin.write(req.model_dump_json(by_alias=True).encode("utf-8"))
                    process.stdin.close()
                except BrokenPipeError:
                    process.stdin.close()
                with os.fdopen(read_fd, encoding="utf-8") as events:
                    read_fd = None
                    for line in events:
                        event = json.loads(line)
                        if event["type"] == "progress":
                            with self.lock:
                                if not self.jobs[task_id]["cancelled"]:
                                    task_manager.update_task(
                                        task_id, event["current"], event["total"], event["message"]
                                    )
                        elif event["type"] == "warning":
                            with self.lock:
                                if not self.jobs[task_id]["cancelled"]:
                                    task_manager.add_warning(task_id, event["warning"])
                        else:
                            outcome = event
                returncode = process.wait()
        except Exception as exc:
            logger.exception("Errore nella gestione della generazione %s", task_id)
            outcome = {"type": "error", "error": str(exc)}
            returncode = None
        finally:
            if write_fd is not None:
                os.close(write_fd)
            if read_fd is not None:
                os.close(read_fd)
            if process is not None and process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
            with self.lock:
                job = self.jobs.pop(task_id)
                if job["cancelled"]:
                    try:
                        mark_interrupted(job["directory"], job["output_prefix"], process is not None)
                    except (OSError, ValueError) as exc:
                        logger.exception("Impossibile registrare l'interruzione %s", task_id)
                        task_manager.fail_task(
                            task_id, f"Generazione interrotta, ma impossibile registrare il marcatore: {exc}"
                        )
                    else:
                        task = task_manager.get_task(task_id)
                        task.update(
                            status="Cancelled",
                            completed=True,
                            message="Generazione interrotta. Potrebbero essere presenti file incompleti.",
                        )
                elif outcome and outcome["type"] == "complete" and returncode == 0:
                    try:
                        clear_regenerated(job["directory"], job["output_prefix"], before)
                    except (OSError, ValueError) as exc:
                        logger.exception("Impossibile aggiornare il marcatore %s", task_id)
                        task_manager.fail_task(
                            task_id, f"Generazione terminata, ma impossibile aggiornare il marcatore: {exc}"
                        )
                    else:
                        task_manager.complete_task(task_id)
                else:
                    error = outcome.get("error") if outcome else None
                    task_manager.fail_task(
                        task_id, error or f"Il processo di generazione è terminato (codice {returncode})."
                    )


generation_tasks = GenerationTasks()
