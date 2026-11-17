import asyncio
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from api import generate
from schemas.generate import GenerateRequest
from services.generation_markers import (
    clear_regenerated,
    interrupted_files,
    mark_interrupted,
    snapshot_interrupted,
)
from services.generation_tasks import GenerationTasks
from state.manager import task_manager


class GenerationCancellationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.exam_dir = Path(self.directory.name) / "Test"
        self.runner = GenerationTasks()
        self.request = GenerateRequest(
            config={"exam": {"name": "Test"}},
            date="2026-01-01",
            is_anonymous=True,
            output_prefix="test",
        )

    def reserve(self):
        return self.runner.reserve("Test", "test", self.directory.name)

    def test_cancel_before_worker_starts(self):
        self.exam_dir.mkdir()
        (self.exam_dir / "test.pdf").write_bytes(b"existing")
        task_id = self.reserve()
        self.assertEqual(self.runner.active(), {
            "task_id": task_id, "working_dir": "Test", "output_prefix": "test",
        })
        self.runner.cancel(task_id)
        with patch("services.generation_tasks.subprocess.Popen") as popen:
            self.runner.run(task_id, self.request)
        popen.assert_not_called()
        self.assertEqual(task_manager.get_task(task_id)["status"], "Cancelled")
        self.assertEqual(interrupted_files(self.exam_dir), set())
        self.assertEqual(len(list(self.exam_dir.glob(".omrexams-interrotto-*.json"))), 1)
        self.assertIsNone(self.runner.active())
        with self.assertRaises(HTTPException) as error:
            self.runner.cancel(task_id)
        self.assertEqual(error.exception.status_code, 409)

    def test_cancel_stops_worker_and_child_and_allows_next_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "child"
            script = (
                "import os, subprocess, sys, time\n"
                "sys.stdin.buffer.read()\n"
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                f"open({str(marker)!r}, 'w').write(str(child.pid))\n"
                "time.sleep(60)\n"
            )
            popen = subprocess.Popen

            def start_test_worker(args, **kwargs):
                return popen([sys.executable, "-c", script], **kwargs)

            self.exam_dir.mkdir()
            (self.exam_dir / "test.pdf").write_bytes(b"partial")
            (self.exam_dir / "test-1.pdf").write_bytes(b"partial")
            (self.exam_dir / "another.pdf").write_bytes(b"complete")
            task_id = self.reserve()
            with patch("services.generation_tasks.subprocess.Popen", side_effect=start_test_worker):
                thread = threading.Thread(target=self.runner.run, args=(task_id, self.request))
                thread.start()
                try:
                    deadline = time.monotonic() + 10
                    while not marker.exists() and time.monotonic() < deadline:
                        time.sleep(0.01)
                    self.assertTrue(marker.exists(), "Il processo figlio non è stato avviato")
                    child_pid = int(marker.read_text())
                    with self.assertRaises(HTTPException) as error:
                        self.reserve()
                    self.assertEqual(error.exception.status_code, 409)
                    self.runner.cancel(task_id)
                finally:
                    if thread.is_alive():
                        self.runner.cancel(task_id)
                    thread.join(timeout=10)
            self.assertFalse(thread.is_alive())
            self.assertEqual(task_manager.get_task(task_id)["status"], "Cancelled")
            self.assertEqual(interrupted_files(self.exam_dir), {"test.pdf", "test-1.pdf"})
            # A killed orphan can briefly remain as a zombie until reaped by init.
            proc_status = Path(f"/proc/{child_pid}/stat")
            if proc_status.exists():
                self.assertEqual(proc_status.read_text().split(") ", 1)[1][0], "Z")
            else:
                with self.assertRaises(ProcessLookupError):
                    os.kill(child_pid, 0)
            self.assertIsNotNone(self.reserve())

    def test_worker_failure_is_reported(self):
        task_id = self.reserve()
        with patch("services.generation_tasks.subprocess.Popen", side_effect=OSError("avvio fallito")):
            self.runner.run(task_id, self.request)
        task = task_manager.get_task(task_id)
        self.assertEqual(task["status"], "Failed")
        self.assertIn("avvio fallito", task["error"])

    def test_worker_warnings_remain_visible_after_completion(self):
        self.exam_dir.mkdir()
        script = (
            "import json, os, sys\n"
            "sys.stdin.buffer.read()\n"
            "with os.fdopen(int(sys.argv[1]), 'w') as output:\n"
            "    output.write(json.dumps({'type': 'warning', 'warning': 'Esame 1, domanda 2'}) + '\\n')\n"
            "    output.write(json.dumps({'type': 'complete'}) + '\\n')\n"
        )
        popen = subprocess.Popen

        def start_test_worker(args, **kwargs):
            return popen([sys.executable, "-c", script, args[-1]], **kwargs)

        task_id = self.reserve()
        with patch("services.generation_tasks.subprocess.Popen", side_effect=start_test_worker):
            self.runner.run(task_id, self.request)
        task = task_manager.get_task(task_id)
        self.assertEqual(task["status"], "Completed")
        self.assertEqual(task["warnings"], ["Esame 1, domanda 2"])

    def test_test_layout_passes_overfull_option_and_returns_warnings(self):
        def create_generator(**kwargs):
            generator = unittest.mock.Mock()
            if kwargs["check_overfull"]:
                generator.process.side_effect = lambda: kwargs["warning_callback"]("Anteprima, domanda 2")
            return generator

        with patch.object(generate, "DATA_DIR", self.directory.name), patch.object(
            generate, "Generate", side_effect=create_generator
        ) as generate_mock:
            for enabled in (False, True):
                with self.subTest(enabled=enabled):
                    request = self.request.model_copy(update={"check_overfull": enabled})
                    result = asyncio.run(generate.test_layout(request))
                    self.assertEqual(generate_mock.call_args.kwargs["check_overfull"], enabled)
                    self.assertEqual(result["warnings"], ["Anteprima, domanda 2"] if enabled else [])

    def test_generation_passes_overfull_option(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                request = self.request.model_copy(update={"check_overfull": enabled})
                manager = unittest.mock.Mock()
                with patch.object(generate, "DATA_DIR", self.directory.name), \
                     patch.object(generate, "Generate") as generate_mock, \
                     patch("services.backup.backup_exam_json"):
                    generate.run_generate_task("worker", request, manager)
                manager.fail_task.assert_not_called()
                self.assertEqual(generate_mock.call_args.kwargs["check_overfull"], enabled)

    def test_worker_receives_question_rule_aliases(self):
        request = GenerateRequest(
            config={"exam": {"name": "Test"}, "questions": [{"from": "missing.md", "draw": 1}]},
            date="2026-01-01",
            is_anonymous=True,
            output_prefix="test",
        )
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"DATA_DIR": directory}):
                task_id = self.reserve()
                self.runner.run(task_id, request)
        task = task_manager.get_task(task_id)
        self.assertEqual(task["status"], "Failed")
        self.assertIn("missing.md", task["error"])

    def test_success_only_clears_regenerated_files(self):
        self.exam_dir.mkdir()
        (self.exam_dir / "test.pdf").write_bytes(b"incomplete")
        (self.exam_dir / "test-1.pdf").write_bytes(b"older incomplete part")
        mark_interrupted(self.exam_dir, "test")
        script = (
            "import json, os, sys\n"
            "sys.stdin.buffer.read()\n"
            f"open({str(self.exam_dir / 'test.pdf')!r}, 'wb').write(b'new complete file')\n"
            "with os.fdopen(int(sys.argv[1]), 'w') as output:\n"
            "    output.write(json.dumps({'type': 'complete'}) + '\\n')\n"
        )
        popen = subprocess.Popen

        def start_test_worker(args, **kwargs):
            return popen([sys.executable, "-c", script, args[-1]], **kwargs)

        task_id = self.reserve()
        with patch("services.generation_tasks.subprocess.Popen", side_effect=start_test_worker):
            self.runner.run(task_id, self.request)
        self.assertEqual(task_manager.get_task(task_id)["status"], "Completed")
        self.assertEqual(interrupted_files(self.exam_dir), {"test-1.pdf"})
        before = snapshot_interrupted(self.exam_dir, "test")
        (self.exam_dir / "test-1.pdf").write_bytes(b"regenerated")
        clear_regenerated(self.exam_dir, "test", before)
        self.assertEqual(interrupted_files(self.exam_dir), set())
        self.assertEqual(list(self.exam_dir.glob(".omrexams-interrotto-*.json")), [])

    def test_clean_working_dir_preserves_marker_on_failed_generation(self):
        self.exam_dir.mkdir()
        (self.exam_dir / "test.pdf").write_bytes(b"partial")
        mark_interrupted(self.exam_dir, "test")
        request = GenerateRequest(
            config={"exam": {"name": "Test"}, "questions": [{"from": "missing.md", "draw": 1}]},
            date="2026-01-01",
            is_anonymous=True,
            output_prefix="test",
            clean_working_dir=True,
        )
        with patch.object(generate, "DATA_DIR", self.directory.name), patch.object(generate, "Generate") as generator:
            generator.return_value.process.side_effect = ValueError("errore di generazione")
            with patch.object(task_manager, "fail_task") as fail_task:
                generate.run_generate_task("worker", request)
        fail_task.assert_called_once()
        self.assertEqual(interrupted_files(self.exam_dir), {"test.pdf"})

    def test_marker_write_failure_is_reported(self):
        task_id = self.reserve()
        self.runner.cancel(task_id)
        with patch("services.generation_tasks.mark_interrupted", side_effect=OSError("disco pieno")):
            self.runner.run(task_id, self.request)
        task = task_manager.get_task(task_id)
        self.assertEqual(task["status"], "Failed")
        self.assertIn("impossibile registrare il marcatore", task["error"])


if __name__ == "__main__":
    unittest.main()
