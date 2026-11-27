import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import zxingcpp
from fastapi import BackgroundTasks, HTTPException
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from api import dashboard, generate
from schemas.generate import GenerateRequest
from services.booklet import _decode_page, _distribution_chunks, create_booklet, create_distribution
from services.generation_markers import mark_interrupted
from state.manager import TaskManager


def make_pdf(path, page_count, blanks=()):
    writer = PdfWriter()
    for index in range(page_count):
        page = writer.add_blank_page(width=595, height=842)
        if index not in blanks:
            stream = DecodedStreamObject()
            stream.set_data(f"/PAGE{index + 1} BMC q Q EMC\n".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as file:
        writer.write(file)


class BookletTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.source = self.directory / "esame speciale #1.pdf"

    def test_decodes_qrs_on_transparent_page(self):
        self.assertEqual(self._decode_transparent_page("1,A"), ("1,A", 4))
        self.assertEqual(self._decode_transparent_page("1{-}2,A"), ("1{-}2,A", 4))

    def _decode_transparent_page(self, identity):
        writer = PdfWriter()
        page = writer.add_blank_page(width=595, height=842)
        commands = ["0 g"]
        for text, x, y in (
            (identity, 30, 700),
            ("(1,2)-(3,4)/(5,6)/14,4,13-15", 450, 130),
        ):
            barcode = zxingcpp.create_barcode(text, zxingcpp.BarcodeFormat.QRCode)
            pixels = np.asarray(zxingcpp.write_barcode_to_image(barcode))
            for row, column in np.argwhere(pixels == 0):
                commands.append(f"{x + int(column) * 2} {y - int(row) * 2} 2 2 re f")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(commands).encode())
        page[NameObject("/Contents")] = writer._add_object(stream)

        return _decode_page(page, 80)

    def test_booklet_separates_exams_preserves_source_and_never_overwrites(self):
        make_pdf(self.source, 8, blanks=(3,))
        original = self.source.read_bytes()
        codes = [("one", 1), ("one", 2), ("one", 3),
                 ("two", 1), ("two", 2), ("two", 3), ("two", 4)]
        with patch("services.booklet._decode_page", side_effect=codes):
            name = create_booklet(str(self.source), lambda *_: None)
        result = PdfReader(self.directory / name)
        self.assertEqual(len(result.pages), 4)
        for page in result.pages:
            self.assertEqual((float(page.mediabox.width), float(page.mediabox.height)), (1190, 842))
        contents = [page.get_contents().get_data() for page in result.pages]
        self.assertIn(b"/PAGE1", contents[0])
        self.assertNotIn(b"/PAGE5", contents[0])
        self.assertIn(b"/PAGE2", contents[1])
        self.assertIn(b"/PAGE3", contents[1])
        self.assertIn(b"/PAGE5", contents[2])
        self.assertIn(b"/PAGE8", contents[2])
        self.assertEqual(self.source.read_bytes(), original)
        with patch("services.booklet._decode_page", side_effect=codes):
            second = create_booklet(str(self.source), lambda *_: None)
        self.assertNotEqual(name, second)
        self.assertTrue((self.directory / name).exists())

    def test_rejects_bad_sequences_and_changed_source_without_publishing(self):
        make_pdf(self.source, 2)
        with patch("services.booklet._decode_page", side_effect=[("one", 1), ("two", 2)]):
            with self.assertRaisesRegex(ValueError, "Sequenza"):
                create_booklet(str(self.source), lambda *_: None)
        self.assertEqual(len(list(self.directory.glob("*.pdf"))), 1)

        def mutate(current, total, message):
            if message.startswith("Preparazione"):
                with self.source.open("ab") as file:
                    file.write(b"\n")

        with patch("services.booklet._decode_page", side_effect=[("one", 1), ("one", 2)]):
            with self.assertRaisesRegex(ValueError, "cambiato"):
                create_booklet(str(self.source), mutate)
        self.assertEqual(len(list(self.directory.glob("*.pdf"))), 1)
        self.assertEqual(list(self.directory.glob(".omrexams-booklet-*")), [])

    def test_interrupted_file_cannot_be_submitted(self):
        make_pdf(self.source, 1)
        mark_interrupted(self.directory, "esame speciale #1")
        with patch.object(dashboard, "DATA_DIR", str(self.directory)):
            with self.assertRaises(HTTPException) as error:
                dashboard.start_booklet(
                    dashboard.BookletRequest(folder="", filename=self.source.name), BackgroundTasks()
                )
        self.assertEqual(error.exception.status_code, 400)

    def test_rejects_non_a4_pdf(self):
        writer = PdfWriter()
        writer.add_blank_page(width=1190, height=842)
        with self.source.open("wb") as file:
            writer.write(file)
        with self.assertRaisesRegex(ValueError, "non è un A4"):
            create_booklet(str(self.source), lambda *_: None)
        self.assertEqual(len(list(self.directory.glob("*.pdf"))), 1)

    def test_distribution_chunks_follow_row_handout_order(self):
        self.assertEqual(
            _distribution_chunks(12, 6),
            [[5, 4, 3, 2, 1, 0], [11, 10, 9, 8, 7, 6]],
        )
        self.assertEqual(
            _distribution_chunks(15, 6),
            [[5, 4, 3, 2, 1, 0], [11, 10, 9, 8, 7, 6], [14, 13, 12]],
        )
        self.assertEqual(_distribution_chunks(8, 3), [[2, 1, 0], [5, 4, 3], [7, 6]])
        self.assertEqual(
            _distribution_chunks(20, 6),
            [[5, 4, 3, 2, 1, 0], [11, 10, 9, 8, 7, 6],
             [17, 16, 15, 14, 13, 12], [19, 18]],
        )
        self.assertEqual(_distribution_chunks(15, 6)[-1], [14, 13, 12])

    def test_distribution_creates_reordered_split_a3_booklets(self):
        make_pdf(self.source, 4)
        codes = [("a", 1), ("b", 1), ("c", 1), ("d", 1)]
        with patch("services.booklet._decode_page", side_effect=codes):
            names = create_distribution(str(self.source), 1, "A3", lambda *_: None)
        self.assertEqual(
            names,
            [f"{i:02d}-esame speciale #1-consegna1-A3.pdf" for i in (1, 2, 3, 4)],
        )
        for name, marker in zip(names, (b"/PAGE1", b"/PAGE2", b"/PAGE3", b"/PAGE4")):
            result = PdfReader(self.directory / name)
            self.assertEqual(len(result.pages), 2)
            self.assertEqual(
                (float(result.pages[0].mediabox.width), float(result.pages[0].mediabox.height)),
                (1190, 842),
            )
            self.assertIn(marker, result.pages[0].get_contents().get_data())
        with patch("services.booklet._decode_page", side_effect=codes):
            second = create_distribution(str(self.source), 1, "A3", lambda *_: None)
        self.assertEqual(second, [f"{name[:-4]}-v2.pdf" for name in names])

    def test_distribution_a3_six_exams_per_stack(self):
        make_pdf(self.source, 12)
        codes = [(str(index), 1) for index in range(12)]
        with patch("services.booklet._decode_page", side_effect=codes):
            names = create_distribution(str(self.source), 6, "A3", lambda *_: None)
        self.assertEqual(len(names), 2)
        for name, indexes in zip(names, ((6, 5, 4, 3, 2, 1), (12, 11, 10, 9, 8, 7))):
            result = PdfReader(self.directory / name)
            self.assertEqual(len(result.pages), 12)
            for page, index in zip(result.pages[::2], indexes):
                self.assertIn(f"/PAGE{index} ".encode(), page.get_contents().get_data())

    def test_distribution_names_sort_numerically_for_many_stacks(self):
        def capture_names(source, progress, build, names):
            return names(100, 1)

        with patch("services.booklet._convert_source", side_effect=capture_names):
            names = create_distribution(str(self.source), 6, "A3", lambda *_: None)
        self.assertEqual(names[0], "001-esame speciale #1-consegna6-A3.pdf")
        self.assertEqual(names[-1], "100-esame speciale #1-consegna6-A3.pdf")
        self.assertEqual(names, sorted(names))

    def test_distribution_collision_keeps_existing_files_and_uses_one_variant(self):
        make_pdf(self.source, 2)
        existing = self.directory / "02-esame speciale #1-consegna1-A4.pdf"
        existing.write_bytes(b"existing")
        with patch("services.booklet._decode_page", side_effect=[("a", 1), ("b", 1)]):
            names = create_distribution(str(self.source), 1, "A4", lambda *_: None)
        self.assertEqual(names, [
            "01-esame speciale #1-consegna1-A4-v2.pdf",
            "02-esame speciale #1-consegna1-A4-v2.pdf",
        ])
        self.assertEqual(existing.read_bytes(), b"existing")
        self.assertFalse((self.directory / "01-esame speciale #1-consegna1-A4.pdf").exists())

    def test_distribution_a4_reorders_exams_and_preserves_padding(self):
        make_pdf(self.source, 8, blanks=(3,))
        codes = [("one", 1), ("one", 2), ("one", 3),
                 ("two", 1), ("two", 2), ("two", 3), ("two", 4)]
        with patch("services.booklet._decode_page", side_effect=codes):
            names = create_distribution(str(self.source), 1, "A4", lambda *_: None)
        self.assertEqual(
            names,
            ["01-esame speciale #1-consegna1-A4.pdf", "02-esame speciale #1-consegna1-A4.pdf"],
        )
        first = PdfReader(self.directory / names[1])
        self.assertEqual(
            [page.get_contents().get_data()[:6] for page in first.pages],
            [b"/PAGE5", b"/PAGE6", b"/PAGE7", b"/PAGE8"],
        )
        second = PdfReader(self.directory / names[0])
        self.assertEqual(len(second.pages), 4)
        self.assertEqual(
            [page.get_contents().get_data()[:6] for page in second.pages[:3]],
            [b"/PAGE1", b"/PAGE2", b"/PAGE3"],
        )
        self.assertIsNone(second.pages[3].get_contents())
        for page in second.pages:
            self.assertEqual((float(page.mediabox.width), float(page.mediabox.height)), (595, 842))

    def test_distribution_a4_six_exams_per_stack(self):
        make_pdf(self.source, 24)
        codes = [(str(index // 2), index % 2 + 1) for index in range(24)]
        with patch("services.booklet._decode_page", side_effect=codes):
            names = create_distribution(str(self.source), 6, "A4", lambda *_: None)
        self.assertEqual(len(names), 2)
        for name, exams in zip(names, ((6, 5, 4, 3, 2, 1), (12, 11, 10, 9, 8, 7))):
            result = PdfReader(self.directory / name)
            self.assertEqual(len(result.pages), 12)
            expected_pages = [page for exam in exams for page in (2 * exam - 1, 2 * exam)]
            for page, index in zip(result.pages, expected_pages):
                self.assertIn(f"/PAGE{index} ".encode(), page.get_contents().get_data())

    def test_distribution_rejects_invalid_parameters(self):
        make_pdf(self.source, 1)
        with self.assertRaisesRegex(ValueError, "mezza fila"):
            create_distribution(str(self.source), 0, "A3", lambda *_: None)
        with self.assertRaisesRegex(ValueError, "Formato"):
            create_distribution(str(self.source), 6, "A5", lambda *_: None)
        self.assertEqual(len(list(self.directory.glob("*.pdf"))), 1)

    def test_distribution_stop_interrupts_without_publishing(self):
        make_pdf(self.source, 4)
        codes = [("a", 1), ("b", 1), ("c", 1), ("d", 1)]
        task_id = dashboard.task_manager.create_task()
        self.assertTrue(dashboard.task_manager.request_cancel(task_id))
        with patch("services.booklet._decode_page", side_effect=codes):
            dashboard.run_distribution_task(task_id, str(self.source), "", 1, "A3")
        task = dashboard.task_manager.get_task(task_id)
        self.assertEqual(task["status"], "Cancelled")
        self.assertIn("interrotta", task["message"])
        self.assertEqual(len(list(self.directory.glob("*.pdf"))), 1)
        self.assertEqual(list(self.directory.glob(".omrexams-booklet-*")), [])

    def test_cancel_is_ignored_once_task_is_completed(self):
        task_id = dashboard.task_manager.create_task()
        dashboard.task_manager.get_task(task_id)["kind"] = "distribution"
        dashboard.task_manager.complete_task(task_id)
        self.assertFalse(dashboard.task_manager.request_cancel(task_id))
        self.assertEqual(dashboard.cancel_distribution(task_id), {"cancelled": False})
        with self.assertRaises(HTTPException):
            dashboard.cancel_distribution("missing")

    def test_generation_a3_converts_each_generated_chunk_after_a4(self):
        request = GenerateRequest(
            config={"exam": {"name": "Test"}, "paper": "A3"},
            date="2026-01-01", is_anonymous=True, num_anonymous_exams=3,
            output_prefix="exam", split=2,
        )
        manager = TaskManager()
        task = manager.create_task()
        with patch.object(generate, "DATA_DIR", str(self.directory)), \
                patch.object(generate, "Generate") as generator, \
                patch("services.backup.backup_exam_json"), \
                patch("services.booklet.create_booklet") as convert:
            generate.run_generate_task(task, request, manager)
        self.assertEqual(generator.call_args.kwargs["paper"], "A4")
        self.assertEqual(
            [Path(call.args[0]).name for call in convert.call_args_list],
            ["exam-1.pdf", "exam-2.pdf"],
        )
        self.assertEqual(manager.get_task(task)["status"], "Completed")

    def test_generation_reports_booklet_failure_and_a4_skips_conversion(self):
        manager = TaskManager()
        with patch.object(generate, "DATA_DIR", str(self.directory)), \
                patch.object(generate, "Generate"), \
                patch("services.backup.backup_exam_json"), \
                patch("services.booklet.create_booklet", side_effect=ValueError("QR non leggibile")) as convert:
            for paper, expected in (("A3", "Failed"), ("A4", "Completed")):
                task = manager.create_task()
                request = GenerateRequest(
                    config={"exam": {"name": "Test"}, "paper": paper},
                    date="2026-01-01", is_anonymous=True, output_prefix="exam",
                )
                generate.run_generate_task(task, request, manager)
                self.assertEqual(manager.get_task(task)["status"], expected)
            self.assertIn("QR non leggibile", manager.get_task(next(iter(manager.tasks)))["error"])
            convert.assert_called_once()


if __name__ == "__main__":
    unittest.main()
