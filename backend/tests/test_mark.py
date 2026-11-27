import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import xlrd
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from tinydb import TinyDB

from api import mark
from schemas.mark import CalculateRequest, FillGradeRosterRequest, ReportRequest
from services.grade_roster import read_student_groups
from services.grading_formula import compile_grading_formula
from services.variant_difficulty import adjusted_comparison, posterior_comparison, variant_difficulty
from services.variant_logistic import logistic_comparisons


FORMULA = """def assegna_punti(correct, marked, missing, wrong, size):
    if not marked:
        return 0, 2
    bonus = 2 if "F" in correct and size == 6 else 1
    return max(0, bonus * len(correct) - 0.25 * len(wrong)), 2
"""


class GradingFormulaTests(unittest.IsolatedAsyncioTestCase):
    def test_legacy_roster_is_read_for_analysis_only_and_preserves_exact_ids(self):
        def cell(kind, value):
            return xlrd.sheet.Cell(kind, value)

        text = xlrd.XL_CELL_TEXT
        rows = [[cell(xlrd.XL_CELL_EMPTY, "")] * 2 for _ in range(23)] + [
            [cell(text, "Matricola"), cell(text, "CDS COD.")],
            [cell(text, "00042"), cell(text, "A")],
            [cell(text, "0-42"), cell(xlrd.XL_CELL_EMPTY, "")],
            [cell(xlrd.XL_CELL_NUMBER, 42.0), cell(text, "B")],
        ]
        sheet = Mock(name="sheet")
        sheet.name = "Iscritti"
        sheet.nrows = len(rows)
        sheet.row.side_effect = rows.__getitem__
        sheet.row_values.side_effect = lambda row: [entry.value for entry in rows[row]]
        book = Mock()
        book.sheet_names.return_value = [sheet.name]
        book.sheet_by_name.return_value = sheet
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "students" / "iscritti.xls"
            path.parent.mkdir()
            path.touch()
            with patch.object(mark, "DATA_DIR", root):
                with self.assertRaises(HTTPException):
                    mark.student_workbook(path.name)
                self.assertEqual(mark.student_workbook(path.name, allow_xls=True), path.resolve())
            with patch("services.grade_roster.xlrd.open_workbook", return_value=book):
                self.assertEqual(read_student_groups(path, "CDS COD.", sheet_name=sheet.name), {
                    "00042": {"course": "A"}, "0-42": {"course": ""}, "42": {"course": "B"},
                })
                with self.assertRaisesRegex(ValueError, "Corso di studio"):
                    read_student_groups(path, "Corso di studio", sheet_name=sheet.name)
                rows[-1][0] = cell(xlrd.XL_CELL_BOOLEAN, 1)
                with self.assertRaisesRegex(ValueError, "Matricola non valida"):
                    read_student_groups(path, "CDS COD.", sheet_name=sheet.name)

    def test_roster_copy_joins_exact_ids_in_thirtieths_and_reports_exceptions(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "Prova"
            folder.mkdir()
            (folder / "exam.json").write_text("{}")
            directory = Path(root) / "students"
            directory.mkdir()
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Voti"
            sheet["B3"] = "tentative_mark"
            for row in (("student_id",), ("0-42", 0.875), ("00042", 0.5), ("ASS-1", "ASS"),
                        ("42", 1), ("extra", 1), ("over", 1.1)):
                sheet.append(row)
            workbook.save(folder / "grades.xlsx")
            workbook.close()
            roster_path = directory / "studenti.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            for row in (("Elenco",), ("Matricola", "Nome", "Voto /30"), ("00042", "A"),
                        ("0-42", "B"), ("ASS-1", "C"), ("manca", "D"), ("over", "E")):
                sheet.append(row)
            workbook.create_sheet("Note")["A1"] = "conservare"
            workbook.save(roster_path)
            workbook.close()
            original = roster_path.read_bytes()
            request = FillGradeRosterRequest(
                working_dir=folder.name, grades_file="grades.xlsx", students_file=roster_path.name,
            )
            with patch.object(mark, "DATA_DIR", root):
                result = mark.export_grade_roster(request)
                self.assertEqual(result["written"], 2)
                self.assertEqual(result["missing_from_grades"], ["manca"])
                self.assertEqual(result["missing_from_roster"], ["42", "extra"])
                self.assertEqual(result["non_numeric"], ["ASS-1"])
                self.assertEqual(result["out_of_range"], ["over"])
                workbook = load_workbook(folder / result["file"])
                try:
                    self.assertEqual([workbook.active.cell(row, 3).value for row in range(3, 8)],
                                     [15, 26.25, None, None, None])
                    self.assertEqual(workbook["Note"]["A1"].value, "conservare")
                finally:
                    workbook.close()
                self.assertEqual(roster_path.read_bytes(), original)
                workbook = load_workbook(roster_path)
                workbook.active.append(("0-42", "Duplicato"))
                workbook.save(roster_path)
                workbook.close()
                before = set(folder.iterdir())
                with self.assertRaisesRegex(HTTPException, "Matricola duplicata"):
                    mark.export_grade_roster(request)
                self.assertEqual(set(folder.iterdir()), before)

    def test_existing_workbooks_are_identified_by_sheet_and_latest_file(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "Prova"
            folder.mkdir()
            (folder / "exam.json").write_text("{}")
            for name, sheet in (
                ("voti.xlsx", "Other"), ("archivio.xlsx", "Voti"),
                ("voti finali.xlsx", "Voti"), ("statistiche.xlsx", "Report"),
            ):
                workbook = Workbook()
                workbook.active.title = sheet
                workbook.save(folder / name)
            with patch.object(mark, "DATA_DIR", root):
                result = mark.get_saved_workbooks(folder.name)
            self.assertEqual(result["grades"], {"file": "voti finali.xlsx"})
            self.assertEqual(result["report"], {"file": "statistiche.xlsx"})

    def test_difficulty_report_flags_a_large_gap_and_excludes_unreliable_answers(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "Prova"
            folder.mkdir()
            sources = Path(root) / "questions"
            sources.mkdir()
            (sources / "variants.md").write_text(
                "---\n## Titolo A {topic:#cicli}\n- [x] A\n- [ ] B\n"
                "---\n## Titolo B {topic:#cicli}\n- [x] A\n- [ ] B\n"
                "---\n## Titolo C {topic:#cicli}\n- [x] A\n- [ ] B\n"
                "---\n## Altra domanda\n- [x] A\n- [ ] B\n"
            )
            with TinyDB(folder / "exam.json") as db:
                for index, n in enumerate((22, 20, 1, 1)):
                    for j in range(n):
                        student = f"{index}-{j}"
                        db.table("exams").insert({
                            "student_id": student, "questions": [["variants.md", index, "A", [0, 1]]],
                        })
                        db.table("correction").insert({
                            "student_id": student, "given_answers": ["A" if index in (0, 2) else ""],
                            "unread_questions": [1] if index == 0 and j == 20 else [],
                            "doubtful": [index == 0 and j == 21],
                        })
            with patch.object(mark, "DATA_DIR", root):
                report = mark.get_variant_difficulty(folder.name)
            metadata = {
                f"{index}-{j}": {"course": str(index), "cohort": "2026/2027"}
                for index, n in enumerate((22, 20, 1, 1)) for j in range(n)
            }
            grouped = variant_difficulty(folder / "exam.json", sources, student_groups=metadata,
                                         dimensions=("course", "cohort"), reference_year=2026, logistic=True)
            self.assertEqual(len(report["groups"]), 1)
            group = report["groups"][0]
            self.assertEqual([row["index"] for row in group["variants"]], [0, 1, 2])
            self.assertEqual(group["variants"][0]["evaluated"], 20)
            self.assertEqual(group["variants"][0]["excluded"], 2)
            self.assertEqual(group["variants"][1]["blank"], 20)
            significant, small_sample, _ = group["comparisons"]
            self.assertEqual(significant["status"], "anomaly")
            self.assertAlmostEqual(significant["gap"], 20 / 22)
            self.assertEqual(significant["harder"], 1)
            self.assertGreater(significant["prob_b_beyond_delta"], 0.95)
            adjusted = grouped["groups"][0]["comparisons"][0]
            self.assertEqual(adjusted["status"], "no_shared_courses")
            self.assertEqual(adjusted["logistic"]["status"], "no_joint_support")
            self.assertEqual(adjusted["pooled"], {key: value for key, value in significant.items() if key not in ("a", "b")})
            self.assertEqual(small_sample["status"], "no_signal")
            self.assertIsNotNone(small_sample["interval"])

    def test_option_diagnostics_restore_original_order_and_show_coverage(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "Prova"
            folder.mkdir()
            questions = Path(root) / "questions"
            questions.mkdir()
            (questions / "variants.md").write_text(
                "---\n## Titolo A {topic:#cicli}\n- [x] A\n- [ ] B\n- [ ] C\n"
                "---\n## Titolo B {topic:#cicli}\n- [x] A\n- [ ] B\n- [ ] C\n"
            )
            samples = [
                (0, "B", [2, 0, 1], "AB", False),  # Original C and A
                (0, "C", [1, 2, 0], "C", False),   # Original A
                (0, "B", [2, 0, 1], "", False),
                (0, "C", [1, 2, 0], "C", True),
                (0, "A", [0, 0, 2], "A", False),
                (0, "A", [0, 1, 2], "Z", False),
                (1, "A", [0, 1, 2], "A", False),
                (1, "A", [1, 2, 0], "A", False),  # Conflicting original key
            ]
            with TinyDB(folder / "exam.json") as db:
                for student, (variant, expected, order, given, doubtful) in enumerate(samples):
                    db.table("exams").insert({
                        "student_id": student, "questions": [["variants.md", variant, expected, order]],
                    })
                    db.table("correction").insert({
                        "student_id": student, "given_answers": [given], "doubtful": [doubtful],
                    })
            with patch.object(mark, "DATA_DIR", root):
                result = mark.get_variant_difficulty(folder.name)
            a, b = result["groups"][0]["variants"]
            self.assertEqual((a["evaluated"], a["correct"], a["blank"]), (5, 2, 1))
            self.assertEqual(a["option_diagnostics"], {
                "status": "ok", "correct_options": 1, "counted": 3,
                "options": [
                    {"label": "A", "expected": True, "marked": 2},
                    {"label": "B", "expected": False, "marked": 0},
                    {"label": "C", "expected": False, "marked": 1},
                ],
            })
            self.assertEqual(b["option_diagnostics"], {"status": "inconsistent"})

    def test_logistic_controls_composition_and_requires_common_support(self):
        x, y = ("A", 0), ("A", 1)
        # Within each stratum the success rates are equal, but the crude rates are 74% vs 26%.
        counts = {
            0: {x: {"n": 90, "correct": 72}, y: {"n": 10, "correct": 2}},
            1: {x: {"n": 10, "correct": 8}, y: {"n": 90, "correct": 18}},
            2: {("B", 3): {"n": 8, "correct": 8}},
        }
        fits = logistic_comparisons(counts, [{"a": 0, "b": 1, "status": "anomaly"},
                                             {"a": 0, "b": 2, "status": "no_shared_courses"}], 0.1)
        fit = fits[0, 1]
        self.assertEqual(fit["status"], "estimated")
        self.assertLess(abs(fit["gap"]), 0.07)
        self.assertLess(fit["interval"][0], 0)
        self.assertGreater(fit["interval"][1], 0)
        self.assertEqual((fit["shared_strata"], fit["shared_n_a"], fit["shared_n_b"]), (2, 100, 100))
        strata = fit["strata"]
        self.assertEqual([(s["course"], s["years"], s["n_a"], s["n_b"]) for s in strata],
                         [("A", 0, 90, 10), ("A", 1, 10, 90)])
        self.assertAlmostEqual(sum(s["gap"] for s in strata) / 2, fit["gap"])
        self.assertTrue(all(s["interval"][0] < 0 < s["interval"][1] for s in strata))
        self.assertEqual(fits[0, 2]["status"], "no_joint_support")

    def test_logistic_handles_separation_and_matches_small_grid_reference(self):
        import numpy as np
        from scipy.special import expit

        stratum = ("A", 0)
        counts = {
            0: {stratum: {"n": 8, "correct": 0}},
            1: {stratum: {"n": 8, "correct": 8}},
        }
        result = logistic_comparisons(counts, [{"a": 0, "b": 1, "status": "anomaly"}], 0.1)[0, 1]
        self.assertEqual(result["status"], "estimated")
        intercept, variant = np.meshgrid(np.linspace(-10, 10, 501), np.linspace(-7, 7, 501))
        p_a = expit(intercept + variant / np.sqrt(2))
        p_b = expit(intercept - variant / np.sqrt(2))
        weight = (1 - p_a)**8 * p_b**8 * np.exp(-0.5 * ((intercept / 2.5)**2 + variant**2))
        expected = weight[p_a - p_b < -0.1].sum() / weight.sum()
        self.assertAlmostEqual(result["prob_a_beyond_delta"], expected, delta=0.01)

    def test_posterior_uses_uncertainty_and_configured_gap(self):
        a = {"index": 0, "evaluated": 20, "correct": 16}
        b = {"index": 1, "evaluated": 20, "correct": 13}
        small = posterior_comparison(a, b, 0.05)
        a.update(evaluated=200, correct=160)
        b.update(evaluated=200, correct=130)
        large = posterior_comparison(a, b, 0.05)
        self.assertEqual(small["status"], "no_signal")
        self.assertEqual(large["status"], "anomaly")
        self.assertLess(small["interval"][0], 0)
        self.assertGreater(large["interval"][0], 0)
        self.assertEqual(posterior_comparison(a, b, 0.20)["status"], "no_signal")
        symmetric = posterior_comparison(a, a, 0)
        self.assertAlmostEqual(symmetric["prob_a_harder"], 0.5, places=7)

    def test_course_adjustment_can_remove_a_signal_due_to_course_composition(self):
        a = {"index": 0, "evaluated": 221, "correct": 183}
        b = {"index": 1, "evaluated": 220, "correct": 38}
        counts_a = {"A": {"n": 200, "correct": 180}, "B": {"n": 20, "correct": 2},
                    "Solo A": {"n": 1, "correct": 1}}
        counts_b = {"A": {"n": 20, "correct": 18}, "B": {"n": 200, "correct": 20}}
        self.assertEqual(posterior_comparison(a, b, 0.05)["status"], "anomaly")
        adjusted = adjusted_comparison(a, b, counts_a, counts_b, 0.05)
        self.assertEqual(adjusted["status"], "no_signal")
        self.assertLess(abs(adjusted["gap"]), 0.05)
        self.assertEqual([row["weight"] for row in adjusted["courses"]], [0.5, 0.5])
        self.assertEqual(adjusted["excluded_a"], 1)
        self.assertEqual(adjusted_comparison(a, b, {"A": counts_a["A"]}, {"B": counts_b["B"]}, 0.05)["status"],
                         "no_shared_courses")

    def test_difficulty_report_loads_courses_from_selected_workbook(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "Prova"
            folder.mkdir()
            students = Path(root) / "students"
            students.mkdir()
            workbook = Workbook()
            workbook.active.title = "Lista"
            workbook.active.append(("Codice", "CdS", "Anno"))
            workbook.active.append(("0-42", "Informatica", "2024/2025"))
            workbook.active.append(("00042", "Matematica", None))
            workbook.active.append((42, "Matematica", 2023))
            workbook.active.append(("nuovo", "Informatica", "2026/27"))
            workbook.active.append(("anziano", "Informatica", "2016/2017"))
            workbook.active.append(("futuro", "Matematica", "2027/2028"))
            workbook.save(students / "lista.xlsx")
            workbook.close()
            with TinyDB(folder / "exam.json") as db:
                db.table("exams").insert_multiple([{"student_id": identity, "questions": [["other.md", 0, "A", [0, 1]]]}
                                                   for identity in ("0-42", "00042", "nuovo", "anziano", "futuro")])
                db.table("correction").insert_multiple([
                    {"student_id": "0-42", "given_answers": ["A"]},
                    {"student_id": "00042", "given_answers": [""], "doubtful": [True]},
                ])
            with patch.object(mark, "DATA_DIR", root):
                args = (folder.name, 7.5, "lista.xlsx", "CdS", "Lista", "Codice", "Anno")
                result = mark.get_variant_difficulty(*args, academic_year="2026/2027", logistic=True)
                with self.assertRaises(HTTPException) as invalid:
                    mark.get_variant_difficulty(*args, academic_year="sconosciuto")
                self.assertEqual(invalid.exception.status_code, 422)
            self.assertTrue(result["adjusted"])
            self.assertTrue(result["logistic_enabled"])
            self.assertEqual(result["delta_pp"], 7.5)
            self.assertEqual(result["reference_year"], 2026)
            self.assertEqual(result["coverage"], {"course": 5, "cohort": 3})
            all_students, _, cohorts, crosses = [section["rows"] for section in result["performance"]]
            self.assertEqual((all_students[0]["evaluated"], all_students[0]["correct"], all_students[0]["assigned"]), (1, 1, 5))
            self.assertEqual([row["labels"] for row in cohorts], [(0,), (2,), (10,), (None,)])
            self.assertEqual(cohorts[-1]["students"], 2)
            self.assertEqual([row["labels"] for row in crosses],
                             [("Informatica", 0), ("Informatica", 2), ("Informatica", 10), ("Matematica", None)])
            self.assertTrue(any("non calcolabili per 1 studenti" in warning for warning in result["warnings"]))

    def test_formula_rejects_unsupported_operations_and_invalid_maximum(self):
        for line in ("import os", "return marked.pop(), 1", "return open('x'), 1",
                     "return 2 ** 100, 1", "while True: pass"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                compile_grading_formula(FORMULA.splitlines()[0] + "\n    " + line)
        invalid = compile_grading_formula(FORMULA.splitlines()[0] + "\n    return 1, 0")
        with self.assertRaisesRegex(ValueError, "massimo maggiore di zero"):
            invalid(set(), set(), set(), set(), 6)

    async def test_calculation_and_report_write_downloadable_workbooks(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "Prova A"
            folder.mkdir()
            with TinyDB(folder / "exam.json") as db:
                db.table("exams").insert({
                    "student_id": "0-42",
                    "questions": [["questions.md", 3, "F", list(range(6))]],
                })
                db.table("correction").insert({
                    "student_id": "0-42", "correct_answers": ["F"], "given_answers": ["AF"],
                })
            with patch.object(mark, "DATA_DIR", root):
                results = await mark.calculate_mark(CalculateRequest(
                    working_dir=folder.name, outputfile="voti prova.xlsx", python_formula=FORMULA,
                ))
                report = await mark.generate_report(ReportRequest(
                    working_dir=folder.name, outputfile="report prova.xlsx",
                ))
                standard = await mark.calculate_mark(CalculateRequest(
                    working_dir=folder.name, outputfile="standard.xlsx",
                ))
                weighted = await mark.calculate_mark(CalculateRequest(
                    working_dir=folder.name, outputfile="pesi.xlsx", use_custom_weights=True,
                ))
                with self.assertRaises(HTTPException) as error:
                    await mark.calculate_mark(CalculateRequest(
                        working_dir=folder.name, outputfile=results["file"], python_formula="invalid",
                    ))
                self.assertEqual(error.exception.status_code, 422)

            for result, points, ratio in ((results, 1.75, 0.875), (standard, 0.75, 0.75), (weighted, 0.67, 0.67)):
                workbook = load_workbook(folder / result["file"], read_only=True)
                try:
                    row = next(row for row in workbook["Voti"].values if row[0] == "0-42")
                    self.assertAlmostEqual(row[-2], points)
                    self.assertAlmostEqual(row[-1], ratio)
                finally:
                    workbook.close()
            workbook = load_workbook(folder / report["file"], read_only=True)
            try:
                self.assertTrue(any(row[0] == "questions.md" for row in workbook["Report"].values))
            finally:
                workbook.close()
