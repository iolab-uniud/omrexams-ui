import io
import os
import tempfile
import unittest
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import quote, unquote

from fastapi import HTTPException, UploadFile
from mistletoe import Document
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, NumberObject, RectangleObject
from wand.color import Color
from wand.image import Image

from api import generate
from omrexams.utils.markdown import DocumentStripRenderer, QuestionRenderer
from schemas.generate import GenerateRequest, PackageExportRequest
from services.generation_markers import mark_interrupted


class EditorImageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp.name)
        self.data_patch = patch.object(generate, "DATA_DIR", str(self.data_dir))
        self.data_patch.start()

    def tearDown(self):
        self.data_patch.stop()
        self.temp.cleanup()

    @staticmethod
    def raster(format="png"):
        with Image(width=120, height=60, background=Color("red")) as image:
            return image.make_blob(format)

    @staticmethod
    def pdf(password=None):
        writer = PdfWriter()
        for width, height, content in [
            (120, 60, b"0 1 0 rg 0 0 120 60 re f"),
            (60, 120, b"0 0 1 rg 0 0 60 120 re f"),
        ]:
            page = writer.add_blank_page(width=width, height=height)
            stream = DecodedStreamObject()
            stream.set_data(content)
            page[NameObject("/Contents")] = writer._add_object(stream)
        if password:
            writer.encrypt(password)
        buffer = io.BytesIO()
        writer.write(buffer)
        return buffer.getvalue()

    def upload(self, contents, name="figure"):
        return generate.upload_image(UploadFile(file=io.BytesIO(contents), filename=name))

    def test_png_and_jpeg_are_validated_and_saved_without_using_the_supplied_filename(self):
        for format in ("png", "jpeg"):
            with self.subTest(format=format):
                result = self.upload(self.raster(format), "../../config.yaml")
                path = self.data_dir / result["path"]
                self.assertTrue(path.is_file())
                self.assertEqual(result["width"], 120)
                self.assertEqual(result["height"], 60)
                self.assertEqual(result["preview_url"], "/api/data/" + result["path"])
                with Image(filename=str(path)) as image:
                    self.assertEqual(image.format, "PNG")
                    self.assertEqual((image.width, image.height), (120, 60))
        self.assertFalse((self.data_dir / "config.yaml").exists())
        self.assertEqual(len(list((self.data_dir / "questions/editor-images").iterdir())), 2)

    def test_invalid_encrypted_and_oversized_uploads_leave_no_files(self):
        for contents, status in [
            (b"", 400),
            (b"<svg/>", 400),
            (b"\x89PNG\r\n\x1a\nbroken", 400),
            (b"%PDF-1.7 broken", 400),
            (self.pdf("password"), 400),
            (b"x" * (generate.MAX_EDITOR_IMAGE_BYTES + 1), 413),
        ]:
            with self.subTest(status=status, prefix=contents[:10]):
                with self.assertRaises(HTTPException) as error:
                    self.upload(contents)
                self.assertEqual(error.exception.status_code, status)
        self.assertEqual(list(self.data_dir.iterdir()), [])

    def test_upload_refuses_a_directory_link_outside_data(self):
        with tempfile.TemporaryDirectory() as outside:
            (self.data_dir / "questions").mkdir()
            (self.data_dir / "questions/editor-images").symlink_to(outside)
            with self.assertRaises(HTTPException) as error:
                self.upload(self.raster())
            self.assertEqual(error.exception.status_code, 400)
            self.assertEqual(list(Path(outside).iterdir()), [])

    def test_pdf_preview_limits_include_crop_box_and_physical_user_units(self):
        for field, value in [
            ("/UserUnit", NumberObject(100)),
            ("/CropBox", RectangleObject([0, 0, 6000, 6000])),
        ]:
            with self.subTest(field=field):
                writer = PdfWriter()
                page = writer.add_blank_page(width=120, height=60)
                page[NameObject(field)] = value
                buffer = io.BytesIO()
                writer.write(buffer)
                with self.assertRaises(HTTPException) as error:
                    self.upload(buffer.getvalue())
                self.assertEqual(error.exception.status_code, 413)
        self.assertEqual(list(self.data_dir.iterdir()), [])

    def test_pdf_keeps_only_first_page_as_vectors_and_creates_a_matching_preview(self):
        result = self.upload(self.pdf(), "figure.pdf")
        vector = PdfReader(str(self.data_dir / result["path"]))
        self.assertEqual(len(vector.pages), 1)
        self.assertEqual(vector.pages[0].get_contents().get_data(), b"0 1 0 rg 0 0 120 60 re f")
        self.assertEqual(float(vector.pages[0].mediabox.height), 60)
        preview = self.data_dir / result["preview_url"].removeprefix("/api/data/")
        with Image(filename=str(preview)) as image:
            self.assertEqual((image.width, image.height), (160, 80))
            self.assertEqual(image.export_pixels(x=80, y=40, width=1, height=1, channel_map="RGB"), [0, 255, 0])

    def test_generated_pdf_actually_contains_question_raster_and_header_vector(self):
        raster = self.upload(self.raster())
        vector = self.upload(self.pdf())
        header_markdown = f'![width=1.200cm]({vector["path"]})'
        with DocumentStripRenderer(basedir=str(self.data_dir)) as renderer:
            header = renderer.render(Document(header_markdown))
            packages = dict(renderer.packages)
        self.assertIn("width=1.200cm", header)
        self.assertIn(str(self.data_dir / vector["path"]), header)
        markdown = (
            f'---\n## Figure ![width=2.000cm]({raster["path"].removeprefix("questions/")})\n'
            "- [x] Correct\n- [ ] Incorrect\n"
        )
        with QuestionRenderer(
            basedir=str(self.data_dir / "questions"),
            student_no="00000", student_name="Image test", shuffle=False,
            exam="Image test", date=datetime(2026, 1, 1),
            header=header, packages=packages, language="italian",
        ) as renderer:
            document = renderer.render(Document(markdown))
            (self.data_dir / "omrexam.cls").write_bytes(
                files("omrexams.texmf").joinpath("omrexam.cls").read_bytes()
            )
            with patch.dict(os.environ, {"TEXINPUTS": str(self.data_dir) + "//:"}):
                document.generate_pdf(
                    str(self.data_dir / "rendered"), compiler="latexmk",
                    compiler_args=["-xelatex", "-shell-escape"], silent=True,
                )
        with Image(filename=str(self.data_dir / "rendered.pdf"), resolution=72) as image:
            pixels = image.export_pixels(channel_map="RGB")
            colors = list(zip(pixels[::3], pixels[1::3], pixels[2::3]))
            self.assertGreater(sum(r > 200 and g < 30 and b < 30 for r, g, b in colors), 100)
            self.assertGreater(sum(g > 200 and r < 30 and b < 30 for r, g, b in colors), 100)

    def test_vector_and_preview_survive_package_export_and_repeated_import(self):
        vector = self.upload(self.pdf())
        relative = vector["path"].removeprefix("questions/")
        (self.data_dir / "questions/library.md").write_text(
            f"---\n## Image ![width=2cm]({relative})\n- [x] Answer\n"
        )
        request = PackageExportRequest(config={
            "exam": {"name": "Images"},
            "questions": [{"from": "library.md", "draw": 1}],
            "header": f'![width=1cm]({vector["path"]})',
        })
        package, _ = generate._build_questions_package(request)
        try:
            contents = package.read()
        finally:
            package.close()
        first = generate._import_questions_archive(contents)
        second = generate._import_questions_archive(contents)
        self.assertEqual(first["config"], second["config"])
        self.assertEqual(second["files"], ["library.md"])
        self.assertEqual(second["warnings"], [])
        self.assertTrue((self.data_dir / vector["path"]).is_file())
        self.assertTrue((self.data_dir / (vector["path"] + ".png")).is_file())
        self.assertEqual(len(list((self.data_dir / "questions").rglob("*.md"))), 1)
        self.assertTrue((self.data_dir / "Images/config/templates/header.md").is_file())

    def test_template_upload_and_save_keep_pdf_and_preview_inside_config(self):
        uploaded = generate.upload_image(
            UploadFile(file=io.BytesIO(self.pdf()), filename="instructions.pdf"), folder="Template test",
        )
        self.assertTrue(uploaded["path"].startswith("Template test/config/assets/"))
        config = {
            "exam": {"name": "Template test"},
            "questions": [{"from": "library.md", "draw": 1}],
            "preamble": f'![]({quote(uploaded["path"], safe="/")})',
        }
        generate.save_configuration(generate.ConfigSaveRequest(config=config))
        loaded = generate.get_config("Template test")
        asset = unquote(loaded["preamble"].removeprefix("![](").removesuffix(")"))
        self.assertTrue(asset.startswith("Template test/config/assets/"))
        self.assertTrue((self.data_dir / asset).is_file())
        self.assertTrue((self.data_dir / (asset + ".png")).is_file())
        self.assertFalse((self.data_dir / "questions").exists())

    def test_header_pdf_retains_13_cm_natural_width_in_the_generated_pdf(self):
        writer = PdfWriter()
        width = 13.595 * 72 / 2.54
        height = 1.532 * 72 / 2.54
        pdf_page = writer.add_blank_page(width=width, height=height)
        stream = DecodedStreamObject()
        stream.set_data(f"0 1 0 rg 0 0 {width} {height} re f".encode())
        pdf_page[NameObject("/Contents")] = writer._add_object(stream)
        buffer = io.BytesIO()
        writer.write(buffer)
        vector = self.upload(buffer.getvalue())
        with DocumentStripRenderer(basedir=str(self.data_dir)) as renderer:
            header = renderer.render(Document(f'![]({vector["path"]})'))
            packages = dict(renderer.packages)
        self.assertIn(r"max width=\linewidth", header)
        self.assertNotIn("width=1.", header)
        with QuestionRenderer(
            basedir=str(self.data_dir / "questions"),
            student_no="00000", student_name="Natural size", shuffle=False,
            exam="Size test", date=datetime(2026, 1, 1), language="italian",
            header=header, packages=packages,
        ) as renderer:
            document = renderer.render(Document("---\n## Question\n- [x] Correct\n- [ ] Incorrect\n"))
            (self.data_dir / "omrexam.cls").write_bytes(
                files("omrexams.texmf").joinpath("omrexam.cls").read_bytes()
            )
            with patch.dict(os.environ, {"TEXINPUTS": str(self.data_dir) + "//:"}):
                document.generate_pdf(
                    str(self.data_dir / "natural"), compiler="latexmk",
                    compiler_args=["-xelatex", "-shell-escape"], silent=True,
                )
        with Image(filename=str(self.data_dir / "natural.pdf"), resolution=72) as image:
            pixels = image.export_pixels(channel_map="RGB")
            green_columns = [
                (index // 3) % image.width for index in range(0, len(pixels), 3)
                if pixels[index] < 30 and pixels[index + 1] > 200 and pixels[index + 2] < 30
            ]
            self.assertTrue(green_columns)
            printed_cm = (max(green_columns) - min(green_columns) + 1) * 2.54 / 72
            self.assertAlmostEqual(printed_cm, 13.595, delta=0.1)

    def test_regeneration_preserves_uploaded_templates_scans_and_other_prefixes(self):
        for save_config in (False, True):
            with self.subTest(save_config=save_config):
                folder = f"Regeneration {save_config}"
                uploaded = generate.upload_image(
                    UploadFile(file=io.BytesIO(self.pdf()), filename="instructions.pdf"), folder=folder,
                )
                config = {
                    "exam": {"name": folder},
                    "questions": [{"from": "task.md", "draw": 1}],
                    "preamble": f'![]({quote(uploaded["path"], safe="/")})',
                }
                generate.save_configuration(generate.ConfigSaveRequest(config=config))
                directory = self.data_dir / folder
                protected = {
                    "scans/scan.pdf": b"scanned responses",
                    "students.xlsx": b"spreadsheet",
                    "instructions.pdf": b"source asset",
                    "other.pdf": b"other exam",
                    "other.json": b"other corrections",
                    "exam-notes.pdf": b"not a generated part",
                    "exam-1-notes.pdf": b"not a generated part",
                }
                for name, contents in protected.items():
                    path = directory / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(contents)
                previous = (
                    "exam.pdf", "exam.json", "exam-01.pdf", "exam-02.pdf",
                    "exam-libretto-A3.pdf", "exam-01-libretto-A3.pdf",
                )
                for name in previous:
                    (directory / name).write_bytes(b"old result")
                mark_interrupted(str(directory), "exam")
                config_files = {
                    path: path.read_bytes() for path in (directory / "config").rglob("*")
                    if path.is_file()
                }
                manager = MagicMock()
                req = GenerateRequest(
                    config=config, date="2026-01-01", is_anonymous=True, output_prefix="exam",
                    clean_working_dir=True, save_config=save_config,
                )
                with patch.object(generate, "Generate") as generator, patch("services.backup.backup_exam_json"):
                    generate.run_generate_task("worker", req, manager)
                manager.fail_task.assert_not_called()
                manager.complete_task.assert_called_once_with("worker")
                generator.return_value.process.assert_called_once()
                for path, contents in config_files.items():
                    self.assertEqual(path.read_bytes(), contents)
                for name, contents in protected.items():
                    self.assertEqual((directory / name).read_bytes(), contents)
                self.assertTrue(list(directory.glob(".omrexams-interrotto-*.json")))
                self.assertTrue(all(not (directory / name).exists() for name in previous))

    def test_missing_template_does_not_remove_previous_outputs_or_rewrite_config(self):
        folder = self.data_dir / "Missing"
        folder.mkdir()
        (folder / "exam.pdf").write_bytes(b"previous exam")
        (folder / "exam.json").write_bytes(b"previous corrections")
        req = GenerateRequest(
            config={
                "exam": {"name": "Missing"},
                "preamble": "![](Missing/config/assets/missing.pdf)",
            },
            date="2026-01-01", is_anonymous=True, output_prefix="exam",
            clean_working_dir=True, save_config=True,
        )
        manager = MagicMock()
        with patch.object(generate, "Generate") as generator:
            generate.run_generate_task("worker", req, manager)
        generator.assert_not_called()
        manager.fail_task.assert_called_once()
        self.assertIn("Immagine del template non trovata", manager.fail_task.call_args.args[1])
        self.assertEqual((folder / "exam.pdf").read_bytes(), b"previous exam")
        self.assertEqual((folder / "exam.json").read_bytes(), b"previous corrections")
        self.assertFalse((folder / "config").exists())

    def test_cleanup_errors_are_reported_instead_of_starting_generation(self):
        folder = self.data_dir / "Cleanup"
        folder.mkdir()
        output = folder / "exam.pdf"
        output.write_bytes(b"previous exam")
        req = GenerateRequest(
            config={"exam": {"name": "Cleanup"}},
            date="2026-01-01", is_anonymous=True, output_prefix="exam", clean_working_dir=True,
        )
        manager = MagicMock()
        with patch.object(generate, "Generate") as generator, patch(
            "api.generate.os.unlink", side_effect=PermissionError("Output non eliminabile"),
        ):
            generate.run_generate_task("worker", req, manager)
        generator.assert_not_called()
        manager.fail_task.assert_called_once()
        self.assertIn("Output non eliminabile", manager.fail_task.call_args.args[1])
        self.assertEqual(output.read_bytes(), b"previous exam")

    def test_real_generation_with_cleanup_and_a_template_uploaded_inside_config(self):
        uploaded = generate.upload_image(
            UploadFile(file=io.BytesIO(self.pdf()), filename="instructions.pdf"), folder="Real generation",
        )
        questions = self.data_dir / "questions"
        questions.mkdir()
        (questions / "task.md").write_text("---\n## Question\n- [x] Correct\n- [ ] Incorrect\n")
        folder = self.data_dir / "Real generation"
        (folder / "exam.pdf").write_bytes(b"old output")
        (folder / "exam.json").write_bytes(b"old corrections")
        request = GenerateRequest(
            config={
                "exam": {"name": "Real generation", "language": "Italian"},
                "questions": [{"from": "task.md", "draw": 1}],
                "preamble": f'![]({quote(uploaded["path"], safe="/")})',
            },
            date="2026-01-01", is_anonymous=True, num_anonymous_exams=1,
            output_prefix="exam", clean_working_dir=True, save_config=True,
        )
        manager = MagicMock()
        previous_cwd = os.getcwd()
        try:
            os.chdir(self.data_dir)
            with patch("services.backup.backup_exam_json"):
                generate.run_generate_task("worker", request, manager)
        finally:
            os.chdir(previous_cwd)
        manager.fail_task.assert_not_called()
        manager.complete_task.assert_called_once_with("worker")
        self.assertTrue((folder / "config/config.yaml").is_file())
        self.assertTrue((self.data_dir / uploaded["path"]).is_file())
        self.assertGreater(len(PdfReader(str(folder / "exam.pdf")).pages), 0)
        self.assertIn("metadata", (folder / "exam.json").read_text())
