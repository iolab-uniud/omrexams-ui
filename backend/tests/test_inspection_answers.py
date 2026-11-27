import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from pypdf import PdfReader, PdfWriter
from tinydb import TinyDB

from api import sort
from omrexams.correct import Correct
from omrexams.mark import Mark


class InspectionAnswerTests(unittest.TestCase):
    def test_student_list_uses_only_the_selected_exams_json(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, student_id in (("current", "00042"), ("other", 99)):
                work = Path(folder) / name
                work.mkdir()
                with TinyDB(work / "exam.json") as db:
                    db.table("exams").insert({
                        "student_id": student_id, "fullname": "Studente di prova", "answers": ["A"],
                    })
            with patch.object(sort, "DATA_DIR", folder):
                self.assertEqual(sort.get_inspection_students("current"), {
                    "students": [{"student_id": "00042", "fullname": "Studente di prova"}],
                })
                self.assertEqual(sort.get_inspection_students("other")["students"][0]["student_id"], "99")
                (Path(folder) / "current" / "another.json").write_text("{}")
                with self.assertRaises(HTTPException) as error:
                    sort.get_inspection_students("current")
                self.assertEqual(error.exception.status_code, 400)

    def test_preview_rotates_each_a3_half_without_changing_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            batch = uuid4()
            source = Path(folder) / "exam" / "inspection" / str(batch) / "1.pdf"
            source.parent.mkdir(parents=True)
            writer = PdfWriter()
            writer.add_blank_page(842, 1190).rotate(270)
            writer.write(source)
            archive = source.read_bytes()
            with patch.object(sort, "DATA_DIR", folder):
                self.assertEqual(sort.get_inspection_format(batch, 1, "exam"), {"paper": "A3"})
                whole = sort.get_inspection_pdf(batch, 1, "exam", rotate=True)
                self.assertEqual(PdfReader(io.BytesIO(whole.body)).pages[0].rotation, 90)
                for half in (0, 1):
                    plain = sort.get_inspection_pdf(batch, 1, "exam", half=half)
                    flipped = sort.get_inspection_pdf(batch, 1, "exam", half=half, rotate=True)
                    page = PdfReader(io.BytesIO(flipped.body)).pages[0]
                    self.assertEqual(page.rotation, 90)
                    self.assertEqual(page.mediabox, PdfReader(io.BytesIO(plain.body)).pages[0].mediabox)
                    self.assertEqual(float(page.mediabox.bottom), 595 * half)
            self.assertEqual(source.read_bytes(), archive)

    def test_archived_half_is_validated_saved_and_merged_by_question_number(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / "exam"
            batch = uuid4()
            archive = work / "inspection" / str(batch)
            archive.mkdir(parents=True)
            for path in (archive / "1.pdf", archive / "2.pdf"):
                writer = PdfWriter()
                writer.add_blank_page(842, 1190)
                writer.write(path)
            database = work / "original.json"
            exam = {"student_id": "0-42", "questions": [["questions.md", n, "A", list(range(6))]
                                                        for n in range(4)]}
            with TinyDB(database) as db:
                db.table("exams").insert(exam)
            reference = {"student_id": "0-42", "half": 1}
            with patch.object(sort, "DATA_DIR", folder):
                self.assertEqual(len(sort.get_inspection_pdf(batch, 1, "exam", half=1).body[:5]), 5)
                request = sort.InspectionReference(**reference)
                preview = sort.get_inspection_questions(batch, 1, "exam", request)
                self.assertEqual(preview["questions"], [
                    {"number": index, "choices": "ABCDEF"} for index in range(1, 5)
                ])
                for overrides in ({"student_id": "0-99"}, {"half": None}):
                    with self.assertRaises(HTTPException):
                        sort.get_inspection_questions(
                            batch, 1, "exam", sort.InspectionReference(**(reference | overrides))
                        )
                for invalid in ({}, {"5": "F"}, {"2": "G"}):
                    with self.assertRaises(HTTPException):
                        sort.submit_inspection_answers(
                            batch, 1, "exam", sort.InspectionAnswers(**reference, answers=invalid)
                        )
                sort.submit_inspection_answers(
                    batch, 1, "exam", sort.InspectionAnswers(**reference, answers={"2": "F", "4": ""})
                )
                self.assertEqual(sort.get_inspection_questions(batch, 1, "exam", request)["answers"],
                                 {"2": "F", "4": ""})
                with self.assertRaisesRegex(HTTPException, "Domande già imputate"):
                    sort.submit_inspection_answers(
                        batch, 2, "exam", sort.InspectionAnswers(**reference, answers={"2": "B"})
                    )
            with TinyDB(database) as db:
                manual = db.table("inspection_answers").all()
            with self.assertRaisesRegex(ValueError, "non ancora integrate"):
                Mark(str(database), str(work / "grades.xlsx")).mark()
            automatic = [
                {"page": "2", "range": [2, 3], "detected_answers": [["C"], ["C"]],
                 "correct_answers": [["A"], ["A"]], "doubtful": [False, False]},
                {"page": "3", "range": [4, 4], "detected_answers": [["B"]],
                 "correct_answers": [["A"]], "doubtful": [True]},
            ]
            merged = Correct.merge_page_answers(exam, automatic, manual)
            self.assertEqual(merged["given_answers"], [[], ["F"], ["C"], []])
            self.assertEqual(merged["doubtful"], [False, False, False, False])
            self.assertEqual(merged["unread_questions"], [1])
            self.assertEqual(merged["inspection_revisions"], [manual[0]["revision"]])
