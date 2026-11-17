import asyncio
import io
import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi import BackgroundTasks, HTTPException
from pypdf import PdfWriter

from api import dashboard
from services.generation_markers import mark_interrupted


class GeneratedPdfTests(unittest.TestCase):
    def test_download_distribution_zip_isolates_series_and_preserves_pdfs(self):
        async def read_response(response):
            return b"".join([chunk async for chunk in response.body_iterator])

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exam = root / "Esame #1"
            exam.mkdir()
            names = [
                "prova-consegna6-A3-01.pdf",
                "prova-consegna6-A3-02.pdf",
                "prova-consegna6-A3-01-2.pdf",
                "prova-consegna6-A3-02-2.pdf",
                "prova-consegna6-A4-01.pdf",
                "altra-consegna6-A3-01.pdf",
                "01-prova-consegna6-A3.pdf",
                "02-prova-consegna6-A3.pdf",
                "01-prova-consegna6-A3-v2.pdf",
                "02-prova-consegna6-A3-v2.pdf",
                "01-prova-consegna6-A4.pdf",
                "01-altra-consegna6-A3.pdf",
            ]
            for name in names:
                writer = PdfWriter()
                writer.add_blank_page(width=1190, height=842)
                with (exam / name).open("wb") as file:
                    writer.write(file)
            for name, timestamp in zip(names, (1700000000, 1700100001, 1700200000, 1700300000)):
                os.utime(exam / name, (timestamp, timestamp))
            (root / names[0]).write_bytes((exam / names[0]).read_bytes())
            with patch.object(dashboard, "DATA_DIR", directory):
                for anchor, expected in (
                    (names[0], names[:2]),
                    (names[2], names[2:4]),
                    (names[6], names[6:8]),
                    (names[8], names[8:10]),
                ):
                    with self.subTest(anchor=anchor):
                        response = dashboard.download_distribution_zip("Esame #1", anchor)
                        self.assertEqual(response.media_type, "application/zip")
                        with zipfile.ZipFile(io.BytesIO(asyncio.run(read_response(response)))) as archive:
                            self.assertEqual(archive.namelist(), expected)
                            for name in expected:
                                self.assertEqual(archive.read(name), (exam / name).read_bytes())
                                modified = time.localtime((exam / name).stat().st_mtime)[:6]
                                self.assertEqual(archive.getinfo(name).date_time, (
                                    *modified[:5], modified[5] - modified[5] % 2,
                                ))

    def test_download_distribution_zip_rejects_missing_or_unsafe_series(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (
                "exam-consegna6-A3-01.pdf", "exam-consegna6-A3-03.pdf",
                "01-exam-consegna6-A3.pdf", "03-exam-consegna6-A3.pdf",
            ):
                writer = PdfWriter()
                writer.add_blank_page(width=1190, height=842)
                with (root / name).open("wb") as file:
                    writer.write(file)
            with patch.object(dashboard, "DATA_DIR", directory):
                for folder, filename, status in (
                    ("", "exam-consegna6-A3-01.pdf", 400),
                    ("", "01-exam-consegna6-A3.pdf", 400),
                    ("../", "exam-consegna6-A3-01.pdf", 404),
                    ("", "../exam-consegna6-A3-01.pdf", 404),
                    ("", "exam.pdf", 400),
                ):
                    with self.subTest(folder=folder, filename=filename), self.assertRaises(HTTPException) as error:
                        dashboard.download_distribution_zip(folder, filename)
                    self.assertEqual(error.exception.status_code, status)

    def test_download_distribution_zip_rejects_duplicate_indexes(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in ("01-exam-consegna6-A3.pdf", "1-exam-consegna6-A3.pdf"):
                writer = PdfWriter()
                writer.add_blank_page(width=1190, height=842)
                with (Path(directory) / name).open("wb") as file:
                    writer.write(file)
            with patch.object(dashboard, "DATA_DIR", directory):
                with self.assertRaises(HTTPException) as error:
                    dashboard.download_distribution_zip("", "01-exam-consegna6-A3.pdf")
                self.assertEqual(error.exception.status_code, 400)

    def test_lists_root_and_exam_pdfs_without_listing_assets_or_nested_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("questions", "tmp", "images", "Esame #1", "Esame #1/corrected"):
                (root / name).mkdir(parents=True)
            for name in (
                "legacy.pdf",
                "Esame #1/parte-1.pdf",
                "Esame #1/parte-2.PDF",
                "Esame #1/config.yaml",
                "Esame #1/corrected/corretto.pdf",
                "questions/allegato.pdf",
                "tmp/test_layout.pdf",
                "images/istruzioni.pdf",
            ):
                path = root / name
                if path.suffix.lower() == ".pdf":
                    writer = PdfWriter()
                    writer.add_blank_page(width=595.28, height=841.89)
                    with path.open("wb") as source:
                        writer.write(source)
                else:
                    path.write_bytes(b"test")
            (root / "Esame #1" / "link.pdf").symlink_to(root / "legacy.pdf")
            (root / "linked-dir").symlink_to(root / "Esame #1", target_is_directory=True)
            mark_interrupted(root / "Esame #1", "parte")

            with patch.object(dashboard, "DATA_DIR", str(root)):
                result = dashboard.get_generated_pdfs()

            self.assertEqual(result["pdfs"], [
                {"folder": "", "filename": "legacy.pdf", "interrupted": False, "paper_format": "A4"},
                {"folder": "Esame #1", "filename": "parte-1.pdf", "interrupted": True, "paper_format": "A4"},
                {"folder": "Esame #1", "filename": "parte-2.PDF", "interrupted": True, "paper_format": "A4"},
            ])

    def test_identifies_a3_by_page_dimensions_not_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, width, height in (
                ("exam.pdf", 1190, 842),
                ("portrait.pdf", 842, 1190),
                ("libretto-A3.pdf", 595, 842),
            ):
                writer = PdfWriter()
                writer.add_blank_page(width=width, height=height)
                with (root / name).open("wb") as source:
                    writer.write(source)
            with patch.object(dashboard, "DATA_DIR", directory):
                result = dashboard.get_generated_pdfs()
            self.assertEqual(
                {pdf["filename"]: pdf["paper_format"] for pdf in result["pdfs"]},
                {"exam.pdf": "A3", "portrait.pdf": "A3", "libretto-A3.pdf": "A4"},
            )

    def test_no_pdfs_returns_empty_list(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(dashboard, "DATA_DIR", directory):
                self.assertEqual(dashboard.get_generated_pdfs(), {"pdfs": []})

    def test_qr_validation_requires_original_a4_and_matching_json(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, width, height in (("exam.pdf", 595, 842), ("booklet.pdf", 1190, 842)):
                writer = PdfWriter()
                writer.add_blank_page(width=width, height=height)
                with (root / name).open("wb") as source:
                    writer.write(source)
            with patch.object(dashboard, "DATA_DIR", directory):
                for filename in ("booklet.pdf", "exam.pdf"):
                    with self.subTest(filename=filename), self.assertRaises(HTTPException) as error:
                        dashboard.start_qr_validation(
                            dashboard.QRValidationRequest(folder="", filename=filename), BackgroundTasks()
                        )
                    self.assertEqual(error.exception.status_code, 400)
                (root / "exam.json").write_text(json.dumps({"exams": {}}))
                background = BackgroundTasks()
                result = dashboard.start_qr_validation(
                    dashboard.QRValidationRequest(folder="", filename="exam.pdf"), background
                )
                self.assertEqual(len(background.tasks), 1)
                self.assertFalse(dashboard.qr_validation_status(result["task_id"])["completed"])


if __name__ == "__main__":
    unittest.main()
