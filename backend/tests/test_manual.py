import json
import io
import tempfile
import unittest
from contextlib import ExitStack, nullcontext
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from pypdf import PdfReader, PdfWriter
from tinydb import TinyDB, where

from api import associate, manual
from schemas.associate import BulkAssociateRequest
from schemas.manual import CompleteManualReviewRequest, ForceAnswerRequest, ForceAnswersRequest, RotateScanRequest
from services import scan_ranges


class ManualIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.folder = root / "exam"
        self.database = self.folder / "exam.json"
        self.sorted = self.folder / "sorted"
        self.sorted.mkdir(parents=True)
        self.ranges = {}
        self.unreadable = set()
        self.reads = []
        stack.enter_context(patch.object(manual, "DATA_DIR", root))
        stack.enter_context(patch.object(associate, "DATA_DIR", root))
        stack.enter_context(patch.object(manual, "read_page_range", self.read))
        for identity in ("0", "0-42", "0-42-9"):
            (self.sorted / f"{identity}-1.png").touch()
        with TinyDB(self.database) as db:
            for identity in (0, "0-42", "0-42-9"):
                db.table("exams").insert({
                    "student_id": identity,
                    "questions": [["questions.md", 0, "A", [0, 1]]],
                    "answers": ["A"],
                })

    def read(self, path):
        name = Path(path).name
        self.reads.append(name)
        if name in self.unreadable:
            return {"range": None, "error": "QR non leggibile"}
        return {"range": self.ranges.get(name, [1, 1]), "error": None}

    def analyze(self, folder="exam"):
        work = self.folder.parent / folder
        scan_ranges.refresh(work / f"{folder}.json", work / "sorted", reader=self.read)

    async def test_missing_pages_and_manual_updates_match_exact_identity(self):
        self.unreadable = {"0-42-1.png", "0-42-2.png"}
        self.analyze()
        rows = (await manual.get_missing("exam"))["missing"]
        for row in rows:
            self.assertEqual([image.split("?")[0] for image in row["images"]],
                             [f'{row["student_id"]}-1.png'])
        (self.sorted / "0-42-2.png").touch()
        self.assertEqual((await manual.get_student_data("exam", "0"))["student_id"], "0")
        self.assertEqual(
            [image.split("?")[0] for image in (await manual.get_student_data("exam", "0-42"))["images"]],
            ["0-42-1.png", "0-42-2.png"],
        )
        student_pages = (await manual.get_student_data("exam", "0-42"))["pages"]
        self.assertEqual([page["page"] for page in student_pages], [1, 2])
        self.assertTrue(all(page["range_error"] for page in student_pages))

        await manual.force_answer(ForceAnswerRequest(
            working_dir="exam", student_id="0-42", question=1, given_answers="B",
        ))
        forced = await manual.get_student_data("exam", "0-42")
        self.assertEqual(forced["answers_status"][0]["marked"], ["B"])
        self.assertEqual(forced["answers_status"][0]["recognized"], [])
        await manual.force_answers(ForceAnswersRequest(
            working_dir="exam", student_id="0-42", answers_list=["A"],
        ))
        self.assertEqual((await manual.get_student_data("exam", "0-42"))["answers_status"][0]["marked"], ["A"])
        self.assertIsNone((await manual.get_student_data("exam", "0"))["correction_data"])
        with self.assertRaises(HTTPException) as error:
            await manual.get_student_data("exam", "0-unknown")
        self.assertEqual(error.exception.status_code, 404)

    async def test_unsorted_students_are_separate_from_sorted_exceptions(self):
        (self.sorted / "0-1.png").unlink()
        (self.sorted / "0-not-a-page.png").touch()
        with TinyDB(self.database) as db:
            db.table("exams").update({"fullname": "Studente di prova"}, where("student_id") == 0)
            db.table("correction").insert_multiple([
                {"student_id": "0", "doubtful": [True]},
                {"student_id": "0-42", "doubtful": [True]},
                {"student_id": "0-42-9", "doubtful": [False]},
            ])

        self.analyze()
        result = await manual.get_missing("exam")

        self.assertEqual(result["unsorted"], [{"student_id": "0", "fullname": "Studente di prova"}])
        self.assertEqual([row["student_id"] for row in result["missing"]], ["0-42"])
        self.assertEqual(result["missing"][0]["images"][0].split("?")[0], "0-42-1.png")

    async def test_missing_pages_come_from_page_ranges_crossed_with_the_exam_questions(self):
        folder = self.folder.parent / "pages"
        (folder / "sorted").mkdir(parents=True)
        manifest = folder / "inspection" / "5b0d1b3e-0000-4000-8000-000000000000" / "pages.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps([{"batch": "b", "number": n, "filename": "s.pdf", "page": n, "half": None}
                                        for n in (1, 2)]))
        pages = {
            "full": {1: [1, 3], 2: [4, 6]},
            "gap": {1: [1, 2], 3: [5, 6]},
            "tail": {1: [1, 3]},
            "blind": {1: [1, 3], 2: None},
        }
        with TinyDB(folder / "pages.json") as db:
            for identity, numbers in pages.items():
                db.table("exams").insert({
                    "student_id": identity, "answers": ["A"] * 6,
                    "questions": [["q.md", index, "A", [0, 1]] for index in range(6)],
                })
                for number, question_range in numbers.items():
                    name = f"{identity}-{number}.png"
                    (folder / "sorted" / name).touch()
                    if question_range:
                        self.ranges[name] = question_range
                    else:
                        self.unreadable.add(name)
        self.analyze("pages")

        result = await manual.get_missing("pages")

        rows = {row["student_id"]: row for row in result["missing"]}
        self.assertEqual({key: (row["missing_pages"], row["uncovered_questions"]) for key, row in rows.items()}, {
            "full": ([], []), "gap": ([2], [3, 4]), "tail": ([], [4, 5, 6]), "blind": ([], []),
        })
        self.assertIn("missing_pages", rows["gap"]["reasons"])
        self.assertIn("missing_pages", rows["tail"]["reasons"])
        self.assertNotIn("missing_pages", rows["full"]["reasons"])
        self.assertNotIn("missing_pages", rows["blind"]["reasons"])
        self.assertEqual(result["unassigned_pages"], 2)
        self.assertEqual(rows["tail"]["unassigned_pages"], 2)

    async def test_missing_requires_analysis_and_reuses_the_cache(self):
        first = await manual.get_missing("exam")
        self.assertEqual((first["analysis_required"], first["pending_pages"], first["missing"]), (True, 3, []))

        results, stored = scan_ranges.refresh(self.database, self.sorted, reader=self.read)
        self.assertEqual((len(results), stored), (3, True))
        self.reads.clear()
        second = await manual.get_missing("exam")
        self.assertEqual((second["analysis_required"], self.reads), (False, []))

        (self.sorted / "0-42-1.png").write_bytes(b"changed")
        third = await manual.get_missing("exam")
        self.assertEqual((third["analysis_required"], third["pending_pages"]), (True, 1))

    async def test_store_keeps_every_cached_row_when_one_is_replaced(self):
        rows = [{"student_id": str(n), "page": 1, "size": 0, "mtime_ns": n, "range": None, "error": None}
                for n in range(1, 6)]
        scan_ranges._store(self.database, rows, nullcontext)
        scan_ranges._store(self.database, [{**rows[1], "mtime_ns": 99}], nullcontext)

        stored = scan_ranges.load_rows(self.database)

        self.assertEqual(sorted(stored), [(str(n), 1) for n in range(1, 6)])
        self.assertEqual(stored[("2", 1)]["mtime_ns"], 99)

    async def test_cache_is_not_written_while_a_correction_is_running(self):
        blocked = scan_ranges.StoreBlocked

        def refuse():
            raise blocked()

        results, stored = scan_ranges.refresh(
            self.database, self.sorted, reader=self.read, guard=lambda: refuse(),
        )
        self.assertEqual((len(results), stored), (3, False))
        self.assertEqual(len(scan_ranges.stale_pages(self.database, self.sorted)), 3)

    async def test_low_answer_coverage_requires_explicit_manual_review(self):
        with TinyDB(self.database) as db:
            db.table("exams").update(
                {
                    "questions": [
                        ["questions.md", index, "A", [0, 1]]
                        for index in range(10)
                    ],
                    "answers": ["A"] * 10,
                },
                where("student_id") == "0-42",
            )
            db.table("correction").insert({
                "student_id": "0-42",
                "correct_answers": [["A"] for _ in range(10)],
                "given_answers": [["A"] for _ in range(6)] + [[] for _ in range(4)],
                "doubtful": [False] * 10,
                "unread_questions": [],
            })

        self.ranges["0-42-1.png"] = [1, 10]
        self.analyze()
        result = await manual.get_missing("exam")
        low_coverage = next(row for row in result["missing"] if row["student_id"] == "0-42")
        self.assertIn("low_answer_coverage", low_coverage["reasons"])
        self.assertEqual(low_coverage["marked_questions"], 6)
        self.assertEqual(low_coverage["answer_coverage"], 0.6)

        await manual.force_answer(ForceAnswerRequest(
            working_dir="exam", student_id="0-42", question=1, given_answers="B",
        ))
        forced = await manual.get_student_data("exam", "0-42")
        self.assertEqual(forced["answers_status"][0]["marked"], ["B"])
        self.assertEqual(forced["answers_status"][0]["recognized"], ["A"])

        await manual.complete_review(CompleteManualReviewRequest(
            working_dir="exam", student_id="0-42",
        ))
        result = await manual.get_missing("exam")
        self.assertNotIn("0-42", [row["student_id"] for row in result["missing"]])

        with TinyDB(self.database) as db:
            db.table("correction").update(
                {"given_answers": [[] for _ in range(10)], "manual_reviewed": False},
                where("student_id") == "0-42",
            )
        result = await manual.get_missing("exam")
        self.assertNotIn("0-42", [row["student_id"] for row in result["missing"]])

    async def test_legacy_pdf_mapping_is_rejected_if_ids_could_be_truncated(self):
        index = self.folder / "corrected" / "sidecar" / "result.pdf.json"
        index.parent.mkdir(parents=True)
        index.write_text(json.dumps({"0": [1, 2, 3]}))
        with self.assertRaises(HTTPException) as error:
            await manual.get_corrected_mapping("exam", "result.pdf")
        self.assertEqual(error.exception.status_code, 409)

        mapping = {"0": [1], "0-42": [2], "0-42-9": [3]}
        index.write_text(json.dumps({"version": 2, "mapping": mapping}))
        self.assertEqual(await manual.get_corrected_mapping("exam", "result.pdf"), {"mapping": mapping})

    async def test_corrected_page_returns_only_requested_page_and_rejects_invalid_paths(self):
        directory = self.folder / "corrected"
        directory.mkdir()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=200)
        writer.add_blank_page(width=300, height=400)
        with (directory / "result.pdf").open("wb") as stream:
            writer.write(stream)

        response = manual.get_corrected_page("exam", "result.pdf", 2)
        pages = PdfReader(io.BytesIO(response.body)).pages
        self.assertEqual(len(pages), 1)
        self.assertEqual(float(pages[0].mediabox.width), 300)
        self.assertEqual(response.media_type, "application/pdf")

        for folder, filename, page in [
            ("exam", "result.pdf", 0), ("exam", "result.pdf", 3),
            ("../", "result.pdf", 1), ("exam", "../result.pdf", 1),
        ]:
            with self.subTest(folder=folder, filename=filename, page=page):
                with self.assertRaises(HTTPException) as error:
                    manual.get_corrected_page(folder, filename, page)
                self.assertEqual(error.exception.status_code, 404)

    async def test_rotate_scan_persists_rotation(self):
        import cv2
        import numpy as np

        path = self.sorted / "0-42-1.png"
        original = np.array([
            [[255, 255, 255], [0, 0, 255]],
            [[0, 255, 0], [0, 0, 0]],
        ], dtype=np.uint8)
        self.assertTrue(cv2.imwrite(str(path), original))
        self.analyze()
        self.reads.clear()

        result = await manual.rotate_scan(RotateScanRequest(
            working_dir="exam", student_id="0-42", page=1,
        ))

        self.assertEqual(result["page"], 1)
        np.testing.assert_array_equal(cv2.imread(str(path)), cv2.rotate(original, cv2.ROTATE_180))
        self.assertEqual(self.reads, ["0-42-1.png"])
        self.assertEqual(scan_ranges.stale_pages(self.database, self.sorted), [])

    async def test_association_renames_only_the_exact_student_pages(self):
        result = await associate.update_associations(BulkAssociateRequest(
            working_dir="exam", associations=[
                {"original_id": "0", "new_student_id": "123", "new_fullname": "Student"},
            ],
        ))
        self.assertEqual(result["updated_count"], 1)
        self.assertEqual({path.name for path in self.sorted.iterdir()},
                         {"123-1.png", "0-42-1.png", "0-42-9-1.png"})
        with TinyDB(self.database) as db:
            self.assertIsNone(db.table("exams").get(where("student_id") == 0))
