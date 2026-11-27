import io
import importlib
import multiprocessing
import asyncio
import signal
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import BackgroundTasks, HTTPException, UploadFile
from pypdf import PdfReader, PdfWriter
from omrexams.utils.qrdecoder import A3PaperDetectedError

from api import sort
from schemas.sort import SortRequest
from services.scan_inspection import archive_pages
from state.manager import TaskCancelled


class WrongPaperSort(sort.Sort):
    def process(self, filename, page):
        (Path(self.sorted) / f"attempted-{page}").touch()
        raise A3PaperDetectedError()


class RecordingSort(sort.Sort):
    def process(self, filename, page, half=None):
        (Path(self.sorted) / f"{page}-{half}").touch()


class SlowSort(sort.Sort):
    def process(self, filename, page):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        (Path(self.sorted) / "worker-started").touch()
        time.sleep(10)


class BoundedReader(io.BytesIO):
    def read(self, size=-1):
        if not 0 < size <= 1024 * 1024:
            raise AssertionError(f"Unbounded upload read: {size}")
        return super().read(size)


class SortUploadTests(unittest.TestCase):
    def test_clean_sort_removes_inspection_but_preserves_originals_and_manual_answers(self):
        for clean in (True, False):
            with self.subTest(clean=clean), tempfile.TemporaryDirectory() as directory:
                work = Path(directory) / "exam"
                scan = work / "scans" / "scan.pdf"
                manual = work / "exam.json"
                inspection = work / "inspection" / str(uuid4()) / "1.pdf"
                sorted_png = work / "sorted" / "previous.png"
                files = {
                    scan: b"original scan",
                    manual: b'{"inspection_answers":{"1":{"answers":{"2":"F"}}}}',
                    inspection: b"archived page",
                    sorted_png: b"sorted page",
                }
                for path, contents in files.items():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(contents)
                task_id = sort.task_manager.create_task()
                self.addCleanup(sort.task_manager.tasks.pop, task_id)
                with patch.object(sort, "DATA_DIR", directory), patch.object(sort, "Sort") as sorter:
                    sorter.return_value.sort.return_value = []
                    sort.run_sort_task(task_id, SortRequest(
                        working_dir="exam", selected_scans=["scan.pdf"], clean_sorted=clean,
                    ))
                self.assertEqual(sort.task_manager.get_task(task_id)["status"], "Completed")
                self.assertEqual(scan.read_bytes(), files[scan])
                self.assertEqual(manual.read_bytes(), files[manual])
                self.assertEqual(inspection.exists(), not clean)
                self.assertEqual(sorted_png.exists(), not clean)

    def test_a3_retry_returns_image_from_successful_200_dpi_decode(self):
        first_image, retry_image = object(), object()
        metadata = {"student_id": "test", "page": 1}
        pdf = io.BytesIO()
        for failure in (RuntimeError("Cannot find qrcodes in page"), None):
            with self.subTest(failure=failure), patch.object(
                sort.Sort, "render_page", side_effect=[first_image, retry_image]
            ) as render, patch(
                "omrexams.sort.qrdecoder.decode", side_effect=[failure, metadata]
            ):
                self.assertEqual(sort.Sort.decode_page(pdf, 600, retry=True), (retry_image, metadata))
                self.assertEqual([call.args[1] for call in render.call_args_list], [600, 200])

    def test_a3_retry_does_not_repeat_successful_or_already_200_dpi_reads(self):
        for dpi, retry, result in ((600, True, {}), (200, True, None), (600, False, None)):
            with self.subTest(dpi=dpi, retry=retry), patch.object(
                sort.Sort, "render_page"
            ) as render, patch("omrexams.sort.qrdecoder.decode", return_value=result):
                self.assertEqual(sort.Sort.decode_page(io.BytesIO(), dpi, retry=retry)[1], result)
                render.assert_called_once()

    def test_a3_retry_does_not_hide_wrong_paper_or_an_unreadable_second_attempt(self):
        for failures, exception, count in (
            ([A3PaperDetectedError()], A3PaperDetectedError, 1),
            ([RuntimeError("Unreadable"), RuntimeError("Still unreadable")], RuntimeError, 2),
        ):
            with self.subTest(exception=exception), patch.object(
                sort.Sort, "render_page"
            ) as render, patch("omrexams.sort.qrdecoder.decode", side_effect=failures):
                with self.assertRaises(exception):
                    sort.Sort.decode_page(io.BytesIO(), 600, retry=True)
                self.assertEqual(render.call_count, count)

    def test_auto_splits_only_a3_pages_and_keeps_source_page_numbers(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "mixed.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=841.89, height=595.28)
            writer.add_blank_page(width=841.68, height=1190.4)
            writer.write(source)
            original = source.read_bytes()
            output = Path(directory) / "sorted"

            discarded = RecordingSort([str(source)], str(output), False).sort()

            self.assertEqual(
                {path.name for path in output.iterdir()}, {"0-None", "1-0", "1-1"}
            )
            self.assertEqual(sorted(page["page"] for page in discarded), [0, 1, 1])
            self.assertEqual({page["half"] for page in discarded if page["page"] == 1}, {0, 1})
            self.assertEqual(source.read_bytes(), original)

    def test_inspection_archives_a3_half_and_survives_removal_of_source(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "exam"
            source = work / "scans" / "scan.pdf"
            source.parent.mkdir(parents=True)
            writer = PdfWriter()
            writer.add_blank_page(width=841.89, height=1190.55)
            writer.write(source)
            original = source.read_bytes()
            batch = uuid4()
            archive_pages(work, str(batch), [
                {"filename": str(source), "page": 0, "half": 1},
            ], lambda: None)
            self.assertEqual(source.read_bytes(), original)
            source.unlink()
            with patch.object(sort, "DATA_DIR", directory):
                status = sort.get_status("exam")
                self.assertEqual(status["inspection_pages"], [{
                    "batch": str(batch), "number": 1, "filename": "scan.pdf", "page": 1, "half": 1,
                }])
                self.assertEqual(status["sorted_png_count"], 0)
                response = sort.get_inspection_pdf(batch, 1, "exam")
                self.assertTrue(response.headers["content-disposition"].startswith("inline"))
                self.assertTrue(sort.get_inspection_pdf(batch, 1, "exam", True).headers[
                    "content-disposition"
                ].startswith("attachment"))
                with self.assertRaises(HTTPException):
                    sort.get_inspection_pdf(batch, 1, "../exam")
                with open(response.path, "rb") as stream:
                    pages = PdfReader(stream).pages
                    self.assertEqual(len(pages), 1)
                    self.assertEqual(float(pages[0].mediabox.bottom), 595)
                    self.assertEqual(float(pages[0].mediabox.height), 595)

    def test_auto_rejects_unknown_geometry_but_manual_override_is_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "nonstandard.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=100, height=100)
            writer.write(source)
            output = Path(directory) / "sorted"
            with self.assertRaisesRegex(ValueError, "Seleziona A4 o A3 manualmente"):
                RecordingSort([str(source)], str(output), False).sort()
            RecordingSort([str(source)], str(output), False).sort(paper="A4")
            self.assertEqual({path.name for path in output.iterdir()}, {"0-None"})

    def test_wrong_paper_stops_the_whole_sort_and_limits_parallel_pages_to_two(self):
        module = importlib.import_module("omrexams.sort")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "scan.pdf"
            writer = PdfWriter()
            for _ in range(20):
                writer.add_blank_page(width=100, height=100)
            writer.write(source)
            output = root / "sorted"
            sorter = WrongPaperSort([str(source)], str(output), False)
            context = multiprocessing.get_context("spawn")
            children_before = {child.pid for child in multiprocessing.active_children()}
            with patch.object(module.mp, "cpu_count", return_value=16), patch.object(
                module.mp, "get_context", return_value=context
            ), patch.object(context, "Process", wraps=context.Process) as process:
                with self.assertRaisesRegex(module.qrdecoder.A3PaperDetectedError, "Seleziona A3"):
                    sorter.sort(paper="A4")

            self.assertEqual(process.call_count, 2)
            self.assertLessEqual(len(list(output.glob("attempted-*"))), 2)
            self.assertEqual(
                {child.pid for child in multiprocessing.active_children()}, children_before
            )

    def test_status_exposes_active_sort_for_reconnecting_pages(self):
        request = SortRequest(working_dir="exam", paper="A3", selected_scans=["scan.pdf"])
        response = asyncio.run(sort.start_sort(request, BackgroundTasks()))
        task_id = response["task_id"]
        self.addCleanup(sort.task_manager.tasks.pop, task_id)
        with tempfile.TemporaryDirectory() as directory, patch.object(sort, "DATA_DIR", directory):
            self.assertEqual(
                sort.get_status(folder="exam")["active_task"],
                {"task_id": task_id, "paper": "A3", "cancel_requested": False},
            )
            self.assertIsNone(sort.get_status(folder="other")["active_task"])
            sort.task_manager.fail_task(task_id, "Seleziona A3")
            self.assertIsNone(sort.get_status(folder="exam")["active_task"])

    def test_cancellation_stops_busy_processes_and_preserves_completed_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "scan.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=100, height=100)
            writer.write(source)
            output = root / "sorted"
            output.mkdir()
            completed = output / "completed.png"
            completed.write_bytes(b"completed page")
            sorter = SlowSort([str(source)], str(output), False)
            deadline = time.monotonic() + 10
            cancel_started = []

            def cancel_when_busy():
                if (output / "worker-started").exists():
                    cancel_started.append(time.monotonic())
                    raise TaskCancelled()
                if time.monotonic() > deadline:
                    self.fail("Worker did not start in time")

            module = importlib.import_module("omrexams.sort")
            children_before = {child.pid for child in multiprocessing.active_children()}
            with patch.object(module.mp, "cpu_count", return_value=1):
                with self.assertRaises(TaskCancelled):
                    sorter.sort(paper="A4", cancel_check=cancel_when_busy)

            self.assertLess(time.monotonic(), deadline)
            self.assertLess(time.monotonic() - cancel_started[0], 3)
            self.assertEqual(completed.read_bytes(), b"completed page")
            self.assertEqual(
                {child.pid for child in multiprocessing.active_children()}, children_before
            )

    def test_upload_copies_in_bounded_chunks_before_publishing(self):
        contents = b"%PDF-1.7\n" + b"x" * (2 * 1024 * 1024 + 17)
        with tempfile.TemporaryDirectory() as directory:
            scans = Path(directory) / "exam" / "scans"
            scans.mkdir(parents=True)
            target = scans / "scan.pdf"
            target.write_bytes(b"previous")
            replace = sort.os.replace

            def publish(source, destination):
                self.assertEqual(target.read_bytes(), b"previous")
                self.assertEqual(Path(source).read_bytes(), contents)
                replace(source, destination)

            with patch.object(sort, "DATA_DIR", directory), patch.object(sort.os, "replace", side_effect=publish):
                result = sort.upload_scan(
                    folder="exam",
                    file=UploadFile(filename="scan.pdf", file=BoundedReader(contents)),
                )

            self.assertEqual(result["status"], "success")
            self.assertEqual(target.read_bytes(), contents)
            self.assertEqual(list(scans.iterdir()), [target])

    def test_cancel_requested_before_sort_does_not_remove_existing_pages(self):
        task_id = sort.task_manager.create_task()
        self.addCleanup(sort.task_manager.tasks.pop, task_id)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "exam" / "sorted" / "existing.png"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"existing page")
            self.assertTrue(sort.cancel_sort(task_id)["cancelled"])

            with patch.object(sort, "DATA_DIR", directory), patch.object(sort, "Sort") as sorter:
                sort.run_sort_task(
                    task_id,
                    SortRequest(working_dir="exam", selected_scans=["scan.pdf"], clean_sorted=True),
                )

            sorter.assert_not_called()
            self.assertEqual(target.read_bytes(), b"existing page")
            task = sort.task_manager.get_task(task_id)
            self.assertTrue(task["completed"])
            self.assertEqual(task["status"], "Cancelled")

    def test_cancel_check_is_passed_to_sort_worker(self):
        task_id = sort.task_manager.create_task()
        self.addCleanup(sort.task_manager.tasks.pop, task_id)
        with tempfile.TemporaryDirectory() as directory:
            scans = Path(directory) / "exam" / "scans"
            scans.mkdir(parents=True)
            (scans / "scan.pdf").touch()
            (scans.parent / "exam.json").write_text("{}")

            def cancel_worker(**kwargs):
                sort.cancel_sort(task_id)
                kwargs["cancel_check"]()
                self.fail("Cancellation should interrupt the worker")

            with patch.object(sort, "DATA_DIR", directory), patch.object(sort, "Sort") as sorter:
                sorter.return_value.sort.side_effect = cancel_worker
                sort.run_sort_task(
                    task_id, SortRequest(working_dir="exam", selected_scans=["scan.pdf"])
                )

            self.assertEqual(sort.task_manager.get_task(task_id)["status"], "Cancelled")

    def test_failed_copy_removes_partial_upload_and_preserves_existing_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            scans = Path(directory) / "exam" / "scans"
            scans.mkdir(parents=True)
            target = scans / "scan.pdf"
            target.write_bytes(b"previous")

            def fail_copy(source, destination, length):
                destination.write(b"partial")
                raise OSError("No space left on device")

            with patch.object(sort, "DATA_DIR", directory), patch.object(
                sort.shutil, "copyfileobj", side_effect=fail_copy
            ):
                with self.assertRaisesRegex(sort.HTTPException, "No space left on device") as error:
                    sort.upload_scan(
                        folder="exam",
                        file=UploadFile(filename="scan.pdf", file=io.BytesIO(b"%PDF-1.7")),
                    )

            self.assertEqual(error.exception.status_code, 500)
            self.assertEqual(target.read_bytes(), b"previous")
            self.assertEqual(list(scans.iterdir()), [target])


if __name__ == "__main__":
    unittest.main()
