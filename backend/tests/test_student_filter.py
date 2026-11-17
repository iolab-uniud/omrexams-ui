import unittest

import pandas as pd

from api.generate import _filter_student_dataframe
from schemas.generate import StudentFilter


class StudentFilterTests(unittest.TestCase):
    def setUp(self):
        self.students = pd.DataFrame({
            "misure compensative": ["DSA", None, "  ", "PDP"],
        })

    def test_equals_and_contains_are_case_insensitive(self):
        exact = _filter_student_dataframe(
            self.students,
            StudentFilter(
                column=" Misure Compensative ",
                operator="equals",
                value="dsa",
            ),
        )
        partial = _filter_student_dataframe(
            self.students,
            StudentFilter(
                column="Misure Compensative",
                operator="contains",
                value="dp",
            ),
        )

        self.assertEqual(exact["misure compensative"].tolist(), ["DSA"])
        self.assertEqual(partial["misure compensative"].tolist(), ["PDP"])

    def test_empty_and_not_empty_conditions_handle_blank_cells(self):
        empty = _filter_student_dataframe(
            self.students,
            StudentFilter(column="Misure Compensative", operator="empty"),
        )
        not_empty = _filter_student_dataframe(
            self.students,
            StudentFilter(column="Misure Compensative", operator="not_empty"),
        )

        self.assertEqual(empty.index.tolist(), [1, 2])
        self.assertEqual(not_empty["misure compensative"].tolist(), ["DSA", "PDP"])

    def test_filter_reports_missing_column_and_no_matches(self):
        with self.assertRaisesRegex(ValueError, "Colonna filtro"):
            _filter_student_dataframe(
                self.students,
                StudentFilter(column="Inesistente", operator="not_empty"),
            )

        with self.assertRaisesRegex(ValueError, "nessuno studente"):
            _filter_student_dataframe(
                self.students,
                StudentFilter(
                    column="Misure Compensative",
                    operator="equals",
                    value="nessun valore",
                ),
            )


if __name__ == "__main__":
    unittest.main()
