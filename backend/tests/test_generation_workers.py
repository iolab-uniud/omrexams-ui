import subprocess
import sys
import textwrap
import unittest


class GenerationWorkerTests(unittest.TestCase):
    def test_worker_failures_and_normal_completion_do_not_hang(self):
        script = textwrap.dedent("""
            import os
            import sys
            import tempfile
            from pypdf import PdfWriter
            from omrexams.generate import Generate

            class Document:
                def generate_pdf(self, filepath, **kwargs):
                    writer = PdfWriter()
                    writer.add_blank_page(width=595, height=842)
                    with open(filepath + ".pdf", "wb") as file:
                        writer.write(file)

            class TestGenerate(Generate):
                def load_rules(self):
                    return []
                def create_exam(self, student, dyslexic):
                    if sys.argv[1] == "failure":
                        raise ValueError("synthetic failure")
                    if sys.argv[1] == "crash":
                        os._exit(3)
                    return Document(), [], []
                def append_exam(self, student, questions, answers):
                    pass

            with tempfile.TemporaryDirectory() as directory:
                os.chdir(directory)
                generator = TestGenerate(
                    config={"exam": {}}, questions=directory,
                    output_prefix="exam", students=[("1", "One"), ("2", "Two")],
                )
                try:
                    generator.process()
                except RuntimeError as error:
                    if sys.argv[1] == "normal":
                        raise
                    print("EXPECTED:", error)
                else:
                    if sys.argv[1] != "normal":
                        raise AssertionError("worker error was not reported")
                    assert os.path.exists("exam.pdf")
                    print("EXPECTED: success")
        """)
        for mode, expected in (
            ("failure", "synthetic failure"),
            ("crash", "worker terminated unexpectedly"),
            ("normal", "EXPECTED: success"),
        ):
            with self.subTest(mode=mode):
                result = subprocess.run(
                    [sys.executable, "-c", script, mode],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn(expected, result.stdout)


if __name__ == "__main__":
    unittest.main()
