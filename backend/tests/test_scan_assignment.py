import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import cv2
import numpy as np
from fastapi import HTTPException
from pypdf import PdfWriter
from tinydb import TinyDB, where

from api import manual
from schemas.manual import AssignPageRequest, CompleteManualReviewRequest, ForceAnswerRequest
from services import scan_assignment, scan_ranges
from services.scan_inspection import list_inspection_pages

IMAGE = np.array([[0, 255], [128, 64]], dtype=np.uint8)


class AssignPageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.folder = root / "exam"
        self.sorted = self.folder / "sorted"
        self.sorted.mkdir(parents=True)
        self.database = self.folder / "exam.json"
        self.ranges, self.unreadable, self.reads = {}, set(), []
        stack.enter_context(patch.object(manual, "DATA_DIR", root))
        stack.enter_context(patch.object(manual, "read_page_range", self.read))
        stack.enter_context(patch.object(scan_assignment, "render_page_image", lambda pdf, resolution: IMAGE.copy()))

        self.batch = uuid4()
        archive = self.folder / "inspection" / str(self.batch)
        archive.mkdir(parents=True)
        for number in (1, 2):
            writer = PdfWriter()
            writer.add_blank_page(width=595, height=842)
            with (archive / f"{number}.pdf").open("wb") as stream:
                writer.write(stream)
        (archive / "pages.json").write_text(json.dumps([
            {"batch": str(self.batch), "number": number, "filename": "scan.pdf", "page": number + 5, "half": None}
            for number in (1, 2)
        ]))
        with TinyDB(self.database) as db:
            for identity in ("100", "200"):
                db.table("exams").insert({
                    "student_id": identity, "answers": ["A"] * 6,
                    "questions": [["q.md", index, "A", [0, 1]] for index in range(6)],
                })
        for name in ("100-1", "100-3", "200-1", "200-2", "200-3", "200-4"):
            (self.sorted / f"{name}.png").touch()
        self.ranges.update({"100-1.png": [1, 2], "100-3.png": [5, 6]})

    def read(self, path):
        name = Path(path).name
        self.reads.append(name)
        if name in self.unreadable:
            return {"range": None, "error": "QR non leggibile"}
        return {"range": self.ranges.get(name, [1, 6]), "error": None}

    def request(self, **changes):
        values = dict(working_dir="exam", batch=self.batch, number=1, student_id="100", page=2)
        return AssignPageRequest(**{**values, **changes})

    def analyze_database(self):
        return scan_ranges.refresh(self.database, self.sorted, reader=self.read)

    async def test_pending_pages_suggest_the_student_of_existing_answers(self):
        with TinyDB(self.database) as db:
            db.table("inspection_answers").insert({
                "student_id": "100", "half": None, "batch": str(self.batch), "number": 1, "answers": {"3": "A"},
            })

        pages = manual.get_unassigned("exam")["pages"]

        self.assertEqual([(page["number"], page["suggested_student"]) for page in pages], [(1, "100"), (2, None)])

    async def test_candidates_are_the_pages_the_student_lacks(self):
        result = manual.get_assign_candidates("exam", "100")

        self.assertEqual((result["present"], result["candidates"]), ([1, 3], [2, 4]))
        self.assertEqual(result["candidate_ranges"], {"2": [3, 4], "4": None})
        self.assertEqual(result["uncovered_questions"], [3, 4])
        self.assertEqual(manual.get_assign_candidates("exam", "200")["candidates"], [])

    async def test_assignment_saves_the_rotated_page_and_marks_the_entry(self):
        result = manual.assign_page(self.request(rotate=True))

        self.assertEqual((result["student_id"], result["page"]), ("100", 2))
        saved = cv2.imread(str(self.sorted / "100-2.png"), cv2.IMREAD_GRAYSCALE)
        np.testing.assert_array_equal(saved, cv2.rotate(IMAGE, cv2.ROTATE_180))
        self.assertEqual([page["number"] for page in list_inspection_pages(self.folder)], [2])
        self.assertEqual([page["number"] for page in manual.get_unassigned("exam")["pages"]], [2])
        self.assertIn("100-2.png", self.reads)
        self.assertEqual(manual.get_assign_candidates("exam", "100")["candidates"], [4])
        with self.assertRaises(HTTPException) as repeated:
            manual.assign_page(self.request())
        self.assertEqual(repeated.exception.status_code, 404)


    async def test_old_assigned_manifest_entries_are_backfilled_as_pending(self):
        with TinyDB(self.database) as db:
            db.table("correction").insert({
                "student_id": "100", "correct_answers": [["A"] for _ in range(6)],
                "given_answers": [["A"] for _ in range(6)], "doubtful": [False] * 6,
                "manual_reviewed": True,
            })
        (self.sorted / "100-2.png").touch()
        self.ranges["100-2.png"] = [3, 4]
        self.analyze_database()
        manifest = self.folder / "inspection" / str(self.batch) / "pages.json"
        entries = json.loads(manifest.read_text())
        entries[0]["assigned"] = {"student_id": "100", "page": 2}
        manifest.write_text(json.dumps(entries))

        rows = {row["student_id"]: row for row in (await manual.get_missing("exam"))["missing"]}

        self.assertIn("assigned_pages", rows["100"]["reasons"])
        self.assertEqual(rows["100"]["assigned_pages"][0]["range"], [3, 4])
        with TinyDB(self.database) as db:
            self.assertFalse(db.table("correction").get(where("student_id") == "100")["manual_reviewed"])
            self.assertTrue(db.table("assigned_pages").get(where("student_id") == "100")["pending"])

    async def test_assignment_creates_pending_manual_imputation_that_survives_recorrection(self):
        # The source page covers 3-4 according to the neighbouring ranges.
        with TinyDB(self.database) as db:
            db.table("correction").insert({
                "student_id": "100", "correct_answers": [["A"] for _ in range(6)],
                "given_answers": [[] for _ in range(6)], "doubtful": [False] * 6,
                "manual_reviewed": True,
            })
        self.unreadable.add("100-2.png")
        self.analyze_database()

        manual.assign_page(self.request())
        pending = (await manual.get_student_data("exam", "100"))["review"]
        self.assertIn("assigned_pages", pending["reasons"])
        self.assertEqual(pending["assigned_pages"], [{
            "student_id": "100", "page": 2, "batch": str(self.batch), "number": 1,
            "half": None, "range": [3, 4], "pending": True,
        }])

        await manual.force_answer(ForceAnswerRequest(
            working_dir="exam", student_id="100", question=3, given_answers="B", page=2,
        ))
        with TinyDB(self.database) as db:
            saved = db.table("inspection_answers").get(where("student_id") == "100")
        self.assertEqual(saved["answers"], {"3": "B"})
        self.assertEqual(saved["batch"], str(self.batch))
        self.assertEqual(saved["number"], 1)

        await manual.complete_review(CompleteManualReviewRequest(working_dir="exam", student_id="100"))
        reviewed = (await manual.get_student_data("exam", "100"))["review"]
        self.assertFalse(reviewed["needs_review"])
        self.assertEqual(reviewed["assigned_pages"], [])
        with TinyDB(self.database) as db:
            self.assertTrue(db.table("correction").get(where("student_id") == "100")["manual_reviewed"])
            self.assertFalse(db.table("assigned_pages").get(where("student_id") == "100")["pending"])

    async def test_assignment_refuses_taken_pages_unknown_students_and_conflicting_answers(self):
        cases = [
            (self.request(page=1), 409),
            (self.request(student_id="999"), 404),
            (self.request(number=9), 404),
            (self.request(student_id="../x"), 400),
        ]
        for request, status in cases:
            with self.subTest(status=status, student=request.student_id, page=request.page):
                with self.assertRaises(HTTPException) as error:
                    manual.assign_page(request)
                self.assertEqual(error.exception.status_code, status)
        with TinyDB(self.database) as db:
            db.table("inspection_answers").insert({
                "student_id": "200", "half": None, "batch": str(self.batch), "number": 1, "answers": {"3": "A"},
            })
        with self.assertRaises(HTTPException) as conflict:
            manual.assign_page(self.request())
        self.assertEqual(conflict.exception.status_code, 409)
        self.assertEqual(sorted(path.name for path in self.sorted.glob("100-*.png")), ["100-1.png", "100-3.png"])

    async def test_unreadable_pages_get_an_inferred_range_and_are_flagged(self):
        self.unreadable.add("100-2.png")
        (self.sorted / "100-2.png").touch()

        data = await manual.get_student_data("exam", "100")
        self.assertEqual([page["inferred_range"] for page in data["pages"]], [None, [3, 4], None])
        self.assertEqual(data["review"]["unreadable_pages"], [{"page": 2, "range": [3, 4]}])
        self.assertIn("unreadable_pages", data["review"]["reasons"])

        scan_ranges.refresh(self.database, self.sorted, reader=self.read)
        rows = {row["student_id"]: row for row in (await manual.get_missing("exam"))["missing"]}
        self.assertIn("unreadable_pages", rows["100"]["reasons"])

    def test_adjacent_unreadable_pages_cannot_be_told_apart(self):
        rows = {
            1: {"range": [1, 2], "error": None}, 2: {"range": None, "error": "x"},
            3: {"range": None, "error": "x"}, 4: {"range": [6, 6], "error": None},
        }
        self.assertEqual(manual._infer_ranges(6, rows), {2: None, 3: None})
        rows[3] = {"range": [5, 5], "error": None}
        self.assertEqual(manual._infer_ranges(6, rows), {2: [3, 4]})
