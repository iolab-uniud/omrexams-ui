import asyncio
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import BackgroundTasks

from api import correct
from schemas.correct import CorrectRequest


class CorrectionCancellationTests(unittest.TestCase):
    def test_running_correction_stops_without_publishing_staged_files(self):
        with tempfile.TemporaryDirectory() as directory:
            exam = Path(directory) / "exam"
            previous_pdf = exam / "corrected" / "results.pdf"
            previous_pdf.parent.mkdir(parents=True)
            (exam / "sorted").mkdir()
            previous_pdf.write_bytes(b"previous PDF")
            database = exam / "exam.json"
            database.write_text('{"previous": true}')
            request = CorrectRequest(working_dir="exam", produce_pdf=True, pdf_filename="results.pdf")
            original_popen = subprocess.Popen

            def start_test_worker(command, **kwargs):
                code = (
                    "import json, os, sys, time; "
                    "staging, _, db, _ = json.load(sys.stdin); "
                    "open(db, 'w').write('{}'); "
                    "open(os.path.join(staging, 'correction.pdf'), 'wb').write(b'partial PDF'); "
                    "os.write(int(sys.argv[1]), b'{\"current\":1,\"total\":3,\"message\":\"Correcting\"}\\n'); "
                    "time.sleep(20)"
                )
                return original_popen([sys.executable, "-c", code, command[-1]], **kwargs)

            with patch.object(correct, "DATA_DIR", directory), patch.object(
                correct.subprocess, "Popen", side_effect=start_test_worker
            ):
                task_id = asyncio.run(correct.start_correct(request, BackgroundTasks()))["task_id"]
                self.addCleanup(correct.task_manager.tasks.pop, task_id)
                thread = threading.Thread(target=correct.run_correct_task, args=(task_id, request))
                thread.start()
                try:
                    task = correct.task_manager.get_task(task_id)
                    deadline = time.monotonic() + 5
                    while task["progress"] != 1 and time.monotonic() < deadline:
                        time.sleep(0.01)
                    self.assertEqual(task["progress"], 1)
                    self.assertEqual(correct.get_status("exam")["active_correction"]["task_id"], task_id)
                finally:
                    cancellation = correct.cancel_correction(task_id)
                    thread.join(timeout=3)
                self.assertEqual(cancellation, {"cancelled": True})
                self.assertFalse(thread.is_alive())
                self.assertEqual(task["status"], "Cancelled")
                self.assertIsNone(correct.get_status("exam")["active_correction"])
            self.assertEqual(json.loads(database.read_text()), {"previous": True})
            self.assertEqual(previous_pdf.read_bytes(), b"previous PDF")
            self.assertEqual(list(exam.glob(".correction-*")), [])
