import asyncio
import hashlib
import io
import json
import stat
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import unquote

from fastapi import HTTPException, UploadFile
from mistletoe import Document

from api import generate
from omrexams.utils.markdown import QuestionRenderer
from schemas.generate import GenerateRequest, PackageExportRequest
from omrexams.configuration import load_config


async def collect_stream(iterator):
    return b"".join([chunk async for chunk in iterator])


class GenerateImportTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.questions_dir = self.data_dir / "questions"
        self.questions_dir.mkdir()
        self.data_dir_patch = patch.object(generate, "DATA_DIR", str(self.data_dir))
        self.data_dir_patch.start()

    def tearDown(self):
        self.data_dir_patch.stop()
        self.temp_dir.cleanup()

    @staticmethod
    def make_archive(entries):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, contents in entries.items():
                archive.writestr(name, contents)
        return buffer.getvalue()

    def test_import_rebases_config_and_image_paths_without_overwriting_existing_files(self):
        existing_question = self.questions_dir / "task.md"
        existing_question.write_text("existing", encoding="utf-8")
        archive = self.make_archive({
            "config.yaml": (
                "exam:\n"
                "  name: Exam\n"
                "  language: Italian\n"
                "questions:\n"
                "  - from: task.md\n"
                "    draw: 1\n"
                "preamble: '![](missing.pdf)'\n"
            ),
            "task.md": "# Question\n![figure](figure.pdf)\n",
            "figure.pdf": b"%PDF-1.4",
        })

        result = generate._import_questions_archive(archive)

        imported_dir = self.questions_dir / result["directory"]
        imported_markdown = imported_dir / "task.md"
        self.assertTrue(imported_markdown.is_file())
        self.assertEqual(existing_question.read_text(encoding="utf-8"), "existing")
        self.assertIn(f"{result['directory']}/figure.pdf", imported_markdown.read_text(encoding="utf-8"))
        self.assertEqual(
            result["config"]["questions"][0]["from"],
            f"{result['directory']}/task.md",
        )
        self.assertTrue(any("missing.pdf" in warning for warning in result["warnings"]))

    def test_profile_package_round_trip_rebases_all_question_rules(self):
        (self.questions_dir / "whole.md").write_text("## Whole")
        (self.questions_dir / "reduced.md").write_text(r"## Reduced" + "\n" + r"$\CIRCLE$")
        request = PackageExportRequest(config={
            "exam": {"name": "Synthetic", "shuffle_answers": True},
            "questions": [{"from": "whole.md", "draw": 3}],
            "profiles": {
                "intero": {},
                "ridotto": {
                    "questions": [{"from": "reduced.md", "draw": 1}],
                    "exam": {"max_questions": 1}, "easyreading": True,
                },
            },
            "profile_selector": {
                "column": "Profilo", "default": "intero",
                "mapping": {"pieno": "ridotto", "intero": "intero", "ridotto": "ridotto"},
            },
        })
        config = request.config.model_dump(by_alias=True, exclude_none=True)
        self.assertEqual(config["profiles"]["intero"], {})
        self.assertNotIn("shuffle_answers", config["profiles"]["ridotto"]["exam"])
        self.assertIn("wasysym", generate._include_question_symbol_packages(config)["packages"])
        package, _ = generate._build_questions_package(request)
        self.addCleanup(package.close)
        result = generate._import_questions_archive(package.read())
        self.assertEqual(result["config"]["questions"][0]["from"], 'whole.md')
        reduced = result["config"]["profiles"]["ridotto"]
        self.assertEqual(reduced["questions"][0]["from"], 'reduced.md')
        self.assertTrue(reduced["easyreading"])
        saved = self.data_dir / result["config_folder"] / "config"
        self.assertTrue((saved / "variants/intero.yaml").is_file())
        self.assertTrue((saved / "variants/ridotto.yaml").is_file())
        self.assertEqual(load_config(saved / "config.yaml"), result["config"])

    def test_import_ignores_student_spreadsheets_in_archive(self):
        archive = self.make_archive({
            "task.md": "# Question",
            "prima_prova_intermedia_2026/ListaStudentiPrimaProvaIntermedia2026.xls": b"student data",
        })

        result = generate._import_questions_archive(archive)

        self.assertEqual(result["files"], [f'{result["directory"]}/task.md'])
        self.assertFalse(
            (self.questions_dir / result["directory"] / "prima_prova_intermedia_2026"
             / "ListaStudentiPrimaProvaIntermedia2026.xls").exists()
        )

    def test_import_resolves_image_reference_by_unique_basename(self):
        archive = self.make_archive({
            "config.yaml": (
                "exam:\n"
                "  name: Exam\n"
                "  language: Italian\n"
                "questions:\n"
                "  - from: task.md\n"
                "    draw: 1\n"
                "preamble: '![](images/omr_instructions.pdf)'\n"
            ),
            "task.md": "## Question\n![Instructions](images/omr_instructions.pdf)\n",
            "omr_instructions.pdf": b"%PDF-1.4 instructions",
        })

        result = generate._import_questions_archive(archive)

        imported_markdown = (
            self.questions_dir / result["directory"] / "task.md"
        ).read_text(encoding="utf-8")
        self.assertIn(
            f"{result['directory']}/omr_instructions.pdf",
            imported_markdown,
        )
        self.assertIn(
            f'questions/{result["directory"]}/omr_instructions.pdf',
            result["config"]["preamble"],
        )
        self.assertTrue(
            (self.questions_dir / result["directory"] / "omr_instructions.pdf").is_file()
        )
        self.assertFalse(any("omr_instructions.pdf" in warning for warning in result["warnings"]))

    def test_existing_imported_config_asset_paths_are_rebased_for_generation(self):
        import_dir = "import_0123456789ab"
        imported_pdf = self.questions_dir / import_dir / "omr_instructions.pdf"
        imported_pdf.parent.mkdir()
        imported_pdf.write_bytes(b"%PDF-1.4 instructions")
        config = {
            "preamble": "![](import_0123456789ab/omr_instructions.pdf)",
            "header": r"\includegraphics{import_0123456789ab/omr_instructions.pdf}",
        }

        normalized = generate._normalize_imported_config_assets(config)

        self.assertEqual(
            normalized["preamble"],
            "![](questions/import_0123456789ab/omr_instructions.pdf)",
        )
        self.assertEqual(
            normalized["header"],
            r"\includegraphics{questions/import_0123456789ab/omr_instructions.pdf}",
        )
        self.assertTrue(
            (
                self.data_dir
                / "questions"
                / "import_0123456789ab"
                / "omr_instructions.pdf"
            ).is_file()
        )

    def test_generation_loads_wasysym_when_referenced_by_selected_questions(self):
        question_file = self.questions_dir / "task.md"
        question_file.write_text(
            r"""---
## Question
$\CIRCLE$
---
""",
            encoding="utf-8",
        )
        config = {
            "questions": [{"from": "task.md", "draw": 1}],
            "packages": {},
        }

        normalized = generate._include_question_symbol_packages(config)

        self.assertEqual(normalized["packages"]["wasysym"], "")

    def test_generation_does_not_add_wasysym_without_circle_symbol(self):
        question_file = self.questions_dir / "task.md"
        question_file.write_text("---\n## Question\nText\n---\n", encoding="utf-8")
        config = {"questions": [{"from": "task.md", "draw": 1}], "packages": {}}

        normalized = generate._include_question_symbol_packages(config)

        self.assertNotIn("wasysym", normalized["packages"])

    def test_import_strips_single_wrapper_directory(self):
        wrapper = "prima_prova_intermedia_2026"
        archive = self.make_archive({
            f"{wrapper}/config.yaml": (
                "exam:\n"
                "  name: Exam\n"
                "  language: Italian\n"
                "questions:\n"
                "  - from: questions/task.md\n"
                "    draw: 1\n"
            ),
            f"{wrapper}/questions/task.md": "# Question\n",
            f"{wrapper}/images/figure.pdf": b"%PDF-1.4 figure",
            "ListaStudenti.xls": b"ignored",
        })

        result = generate._import_questions_archive(archive)

        self.assertEqual(
            result["files"],
            [f'{result["directory"]}/questions/task.md'],
        )
        self.assertFalse(
            (self.questions_dir / result["directory"] / wrapper).exists()
        )
        self.assertTrue(
            (self.questions_dir / result["directory"] / "images" / "figure.pdf").is_file()
        )
        self.assertEqual(
            result["config"]["questions"][0]["from"],
            f'{result["directory"]}/questions/task.md',
        )

    def test_archive_path_traversal_is_rejected(self):
        archive = self.make_archive({"../outside.md": "# Question"})

        with self.assertRaises(HTTPException) as error:
            generate._import_questions_archive(archive)

        self.assertEqual(error.exception.status_code, 400)
        self.assertEqual(list(self.questions_dir.iterdir()), [])

    def test_symbolic_links_are_rejected(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            link = zipfile.ZipInfo("link.md")
            link.create_system = 3
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(link, "../outside.md")

        with self.assertRaises(HTTPException) as error:
            generate._import_questions_archive(buffer.getvalue())

        self.assertEqual(error.exception.status_code, 400)
        self.assertEqual(list(self.questions_dir.iterdir()), [])

    def test_malformed_yaml_is_reported(self):
        with self.assertRaises(HTTPException) as error:
            generate._load_yaml_config(b"exam: [")

        self.assertEqual(error.exception.status_code, 400)

    def test_missing_question_replacement_is_saved_without_overwriting_existing_files(self):
        existing_question = self.questions_dir / "task.md"
        existing_question.write_text("existing", encoding="utf-8")
        upload = UploadFile(filename="task.md", file=io.BytesIO(b"# Replacement"))

        result = asyncio.run(generate.upload_question_replacement(upload))

        replacement = self.questions_dir / result["file"]
        self.assertTrue(replacement.is_file())
        self.assertEqual(replacement.read_text(encoding="utf-8"), "# Replacement")
        self.assertEqual(existing_question.read_text(encoding="utf-8"), "existing")

    def test_missing_question_replacement_rejects_path_names(self):
        upload = UploadFile(filename="../task.md", file=io.BytesIO(b"# Invalid"))

        with self.assertRaises(HTTPException) as error:
            asyncio.run(generate.upload_question_replacement(upload))

        self.assertEqual(error.exception.status_code, 400)
        self.assertEqual(list(self.questions_dir.iterdir()), [])

    def test_legacy_oneparchoices_setting_emits_inline_choices(self):
        renderer = QuestionRenderer(
            language="italian",
            date=datetime.now(),
            exam="Test",
            student_no="1",
            student_name="Student",
            shuffle=False,
            test=True,
            oneparchoices=True,
        )
        with renderer:
            output = renderer.render(Document("---\n## Question\n- [x] First\n- [ ] Second\n---\n"))

        self.assertIn(r"\begin{oneparchoices}", output.dumps())

    def test_exported_package_contains_manifest_and_round_trips(self):
        (self.questions_dir / "task.md").write_text(
            "# Exam\n![Figure](figure.pdf)\n", encoding="utf-8"
        )
        (self.questions_dir / "other.md").write_text("# Unselected question\n", encoding="utf-8")
        (self.questions_dir / "figure.pdf").write_bytes(b"%PDF-1.4 test")
        template_asset = "config/assets/" + hashlib.sha256(b"%PDF-1.4 test").hexdigest()[:24] + ".pdf"
        request = PackageExportRequest.model_validate({
            "config": {
                "exam": {"name": "Package Exam", "language": "it"},
                "questions": [{"from": "task.md", "draw": 1}],
                "preamble": "![](figure.pdf)",
            },
            "metadata": {
                "description": "Midterm",
                "course": "Algorithms",
                "author": "Instructor",
                "notes": "Draft",
            },
        })

        response = generate.export_questions_package(request)
        package_bytes = asyncio.run(collect_stream(response.body_iterator))
        self.assertEqual(response.media_type, "application/zip")
        self.assertEqual(response.headers["x-package-warning-count"], "0")
        self.assertIn("attachment;", response.headers["content-disposition"])

        with zipfile.ZipFile(io.BytesIO(package_bytes)) as archive:
            names = set(archive.namelist())
            self.assertEqual(
                names,
                {
                    "config/config.yaml",
                    "config/templates/preamble.md",
                    "manifest.json",
                    "questions/task.md",
                    "questions/other.md",
                    "questions/figure.pdf",
                    template_asset,
                },
            )
            manifest = json.loads(archive.read("manifest.json"))
            self.assertEqual(manifest["format"], "omrexams-package")
            self.assertEqual(manifest["format_version"], 1)
            self.assertEqual(manifest["metadata"]["course"], "Algorithms")
            self.assertEqual(
                {record["path"] for record in manifest["files"]},
                {
                    "config/config.yaml",
                    "config/templates/preamble.md",
                    "questions/task.md",
                    "questions/other.md",
                    "questions/figure.pdf",
                    template_asset,
                },
            )

        imported = generate._import_questions_archive(package_bytes)
        self.assertFalse(any("templates/" in file for file in generate.get_files()["questions"]))
        imported_question = self.questions_dir / "task.md"
        self.assertEqual(imported["metadata"]["author"], "Instructor")
        self.assertEqual(imported["warnings"], [])
        self.assertIn('other.md', imported["files"])
        self.assertEqual(
            imported["config"]["questions"][0]["from"],
            'task.md',
        )
        self.assertIn(
            'figure.pdf',
            imported_question.read_text(encoding="utf-8"),
        )
        self.assertIn(f'/config/assets/{Path(template_asset).name}', imported["config"]["preamble"])
        self.assertTrue(
            (
                self.data_dir
                / unquote(imported["config"]["preamble"].removeprefix("![](").removesuffix(")"))
            ).is_file()
        )

    def test_saving_and_loading_modular_profiles_preserves_seed_and_overrides(self):
        from api.generate import ConfigSaveRequest
        config = {
            "exam": {"name": "Synthetic"}, "seed": 0, "header": "Shared header",
            "questions": [{"from": "whole.md", "draw": 3}],
            "profiles": {"intero": {}, "ridotto": {"easyreading": True}},
            "profile_selector": {
                "default": "intero",
                "rules": [
                    {"column": "Category", "operator": "equals", "value": "special", "profile": "ridotto"},
                    {"column": "Flag", "operator": "not_empty", "profile": "ridotto"},
                ],
            },
        }
        saved = generate.save_configuration(ConfigSaveRequest(config=config))
        root = self.data_dir / saved["folder"] / "config"
        self.assertTrue((root / "variants" / "intero.yaml").is_file())
        self.assertEqual((root / "templates" / "header.md").read_text(), "Shared header")
        loaded = generate.get_config(saved["folder"])
        self.assertEqual(loaded["seed"], 0)
        self.assertEqual(loaded["profiles"]["intero"], {})
        self.assertTrue(loaded["profiles"]["ridotto"]["easyreading"])
        self.assertEqual(loaded["profile_selector"]["rules"], config["profile_selector"]["rules"])
        self.assertIn("config/config.yaml", generate.get_files()["configs_by_dir"]["Synthetic"])

    def test_native_package_restores_original_paths_and_does_not_nest_repeated_imports(self):
        bank = self.questions_dir / "import_original"
        bank.mkdir()
        (bank / "task.md").write_text(
            "## Question ![](import_original/figure.pdf)\n- [x] Answer\n", encoding="utf-8"
        )
        (bank / "figure.pdf").write_bytes(b"%PDF-1.4 figure")
        request = PackageExportRequest(config={
            "exam": {"name": "Original"},
            "questions": [{"from": "import_original/task.md", "draw": 1}],
            "seed": 0, "header": "![](questions/import_original/figure.pdf)",
        })
        package, _ = generate._build_questions_package(request)
        self.addCleanup(package.close)
        contents = package.read()
        first = generate._import_questions_archive(contents)
        second = generate._import_questions_archive(contents)
        self.assertEqual(first["files"], ["import_original/task.md"])
        self.assertEqual(second["config"], first["config"])
        self.assertEqual(second["config"]["seed"], 0)
        self.assertEqual(second["warnings"], [])
        self.assertEqual(
            set(generate.get_files()["questions"]), {"import_original/task.md"}
        )
        self.assertEqual(
            set(path.name for path in self.questions_dir.iterdir()), {"import_original"}
        )
        config_path = self.data_dir / "Original/config/config.yaml"
        self.assertEqual(load_config(config_path), second["config"])
        self.assertTrue((config_path.parent / "templates/header.md").is_file())

    def test_native_package_asks_before_conflicts_and_supports_keep_or_safe_copy(self):
        source = self.questions_dir / "task.md"
        source.write_text("## Package version\n- [x] Answer\n", encoding="utf-8")
        package, _ = generate._build_questions_package(PackageExportRequest(config={
            "exam": {"name": "Conflict"}, "questions": [{"from": "task.md", "draw": 1}],
        }))
        self.addCleanup(package.close)
        contents = package.read()
        source.write_text("## Existing version\n- [x] Answer\n", encoding="utf-8")
        with self.assertRaises(HTTPException) as error:
            generate._import_questions_archive(contents)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(error.exception.detail["files"], ["questions/task.md"])
        self.assertEqual(list(self.data_dir.iterdir()), [self.questions_dir])
        kept = generate._import_questions_archive(contents, "keep")
        self.assertEqual(kept["config"]["questions"][0]["from"], "task.md")
        self.assertEqual(source.read_text(), "## Existing version\n- [x] Answer\n")
        existing_config = (self.data_dir / "Conflict/config/config.yaml").read_bytes()
        copied = generate._import_questions_archive(contents, "copy")
        copied_source = self.questions_dir / copied["config"]["questions"][0]["from"]
        self.assertEqual(copied_source.read_text(), "## Package version\n- [x] Answer\n")
        self.assertNotEqual(copied["config_folder"], "Conflict")
        self.assertEqual((self.data_dir / "Conflict/config/config.yaml").read_bytes(), existing_config)
        self.assertEqual(source.read_text(), "## Existing version\n- [x] Answer\n")

    def test_copying_a_conflicting_asset_retargets_dependent_questions_and_config(self):
        source = self.questions_dir / "task.md"
        source.write_text("## Image ![](figure.pdf)\n- [x] Answer\n", encoding="utf-8")
        asset = self.questions_dir / "figure.pdf"
        asset.write_bytes(b"package figure")
        package, _ = generate._build_questions_package(PackageExportRequest(config={
            "exam": {"name": "Images"}, "questions": [{"from": "task.md", "draw": 1}],
            "header": "![](questions/figure.pdf)",
        }))
        self.addCleanup(package.close)
        contents = package.read()
        asset.write_bytes(b"existing figure")
        with self.assertRaises(HTTPException) as error:
            generate._import_questions_archive(contents)
        self.assertEqual(error.exception.detail["files"], ["questions/figure.pdf"])
        result = generate._import_questions_archive(contents, "copy")
        question = self.questions_dir / result["config"]["questions"][0]["from"]
        copied_asset = question.parent / "figure.pdf"
        self.assertEqual(copied_asset.read_bytes(), b"package figure")
        self.assertIn(copied_asset.relative_to(self.questions_dir).as_posix(), question.read_text())
        header_path = result["config"]["header"].removeprefix("![](").removesuffix(")")
        self.assertTrue(header_path.startswith("Images/config/assets/"))
        self.assertEqual((self.data_dir / header_path).read_bytes(), b"package figure")
        self.assertEqual(asset.read_bytes(), b"existing figure")
        self.assertEqual(source.read_text(), "## Image ![](figure.pdf)\n- [x] Answer\n")

    def test_config_only_conflicts_are_confirmed_without_duplicating_the_library(self):
        (self.questions_dir / "task.md").write_text("## Question\n- [x] Answer\n")
        config = {"exam": {"name": "Config"}, "seed": 1,
                  "questions": [{"from": "task.md", "draw": 1}]}
        generate.save_configuration(generate.ConfigSaveRequest(config=config))
        request = PackageExportRequest(config={**config, "seed": 2})
        package, _ = generate._build_questions_package(request)
        self.addCleanup(package.close)
        contents = package.read()
        with self.assertRaises(HTTPException) as error:
            generate._import_questions_archive(contents)
        self.assertEqual(error.exception.detail["files"], ["Config/config"])
        kept = generate._import_questions_archive(contents, "keep")
        self.assertEqual(kept["config"]["seed"], 1)
        copied = generate._import_questions_archive(contents, "copy")
        self.assertEqual(copied["config"]["seed"], 2)
        self.assertNotEqual(copied["config_folder"], "Config")
        self.assertEqual(generate.get_config("Config")["seed"], 1)
        self.assertEqual(generate.get_files()["questions"], ["task.md"])

    def test_variant_file_names_are_normalized_without_changing_labels_or_colliding(self):
        config = {
            "exam": {"name": "Names"}, "questions": [{"from": "task.md", "draw": 1}],
            "profiles": {"Esame Intero": {}, "Esame Ridotto": {}, "À B": {}, "A B": {}},
            "profile_selector": {"default": "Esame Intero", "rules": []},
        }
        saved = generate.save_configuration(generate.ConfigSaveRequest(config=config))
        root = self.data_dir / saved["folder"] / "config"
        self.assertTrue((root / "variants/esame_intero.yaml").is_file())
        self.assertTrue((root / "variants/esame_ridotto.yaml").is_file())
        names = [path.name for path in (root / "variants").iterdir()]
        self.assertEqual(len(names), 4)
        self.assertTrue(all(name == name.lower() and "%" not in name and " " not in name for name in names))
        self.assertEqual(load_config(root / "config.yaml")["profiles"], config["profiles"])

    def test_copying_conflicting_wildcard_questions_keeps_the_original_group(self):
        (self.questions_dir / "a.md").write_text("## Package A\n- [x] Answer\n")
        (self.questions_dir / "b.md").write_text("## Package B\n- [x] Answer\n")
        package, _ = generate._build_questions_package(PackageExportRequest(config={
            "exam": {"name": "Wildcard"}, "questions": [{"from": "*.md", "draw": 1}],
        }))
        self.addCleanup(package.close)
        contents = package.read()
        (self.questions_dir / "a.md").write_text("## Existing A\n- [x] Answer\n")
        copied = generate._import_questions_archive(contents, "copy")
        pattern = copied["config"]["questions"][0]["from"]
        matches = list(self.questions_dir.glob(pattern))
        self.assertEqual({path.name for path in matches}, {"a.md", "b.md"})
        self.assertIn("Package A", next(path for path in matches if path.name == "a.md").read_text())
        self.assertIn("Existing A", (self.questions_dir / "a.md").read_text())

    def test_unknown_excel_profile_does_not_clean_existing_outputs(self):
        import pandas as pd
        from schemas.generate import ProfileSelector
        folder = self.data_dir / "Synthetic"
        folder.mkdir()
        (folder / "existing.pdf").write_bytes(b"original")
        students = self.data_dir / "students"
        students.mkdir()
        (students / "synthetic.xlsx").touch()
        req = GenerateRequest(
            config={
                "exam": {"name": "Synthetic"},
                "excel": {"fields": {"id": "id", "name": "name", "surname": "surname"}},
                "profiles": {"intero": {}, "ridotto": {}},
                "profile_selector": {
                    "column": "Profilo", "default": "intero", "mapping": {"pieno": "ridotto"}
                },
            },
            date="2026-01-01", is_anonymous=False, selected_student_file="synthetic.xlsx",
            output_prefix="exam", clean_working_dir=True, save_config=True,
        )
        frame = pd.DataFrame({"id": ["1"], "name": ["Synthetic"], "surname": ["Student"], "Profilo": ["unknown"]})
        manager = MagicMock()
        with patch("pandas.read_excel", return_value=frame):
            generate.run_generate_task("synthetic", req, manager)
        self.assertIn("riga Excel 2", manager.fail_task.call_args.args[1])
        self.assertEqual((folder / "existing.pdf").read_bytes(), b"original")
        self.assertFalse((folder / "config").exists())
        req.config.profile_selector = ProfileSelector(
            default="intero",
            rules=[{"column": "Missing", "operator": "not_empty", "profile": "ridotto"}],
        )
        manager.reset_mock()
        with patch("pandas.read_excel", return_value=frame):
            generate.run_generate_task("synthetic", req, manager)
        self.assertIn("non trovata", manager.fail_task.call_args.args[1])
        self.assertEqual((folder / "existing.pdf").read_bytes(), b"original")
        self.assertFalse((folder / "config").exists())

    def test_excel_columns_endpoint_returns_headers_not_student_records(self):
        import pandas as pd
        folder = self.data_dir / "students"
        folder.mkdir()
        excel = folder / "synthetic.xlsx"
        pd.DataFrame({
            "Matricola": [1], "Nome": ["Synthetic"], "Misure Compensative": ["Example"]
        }).to_excel(excel, index=False)
        self.assertEqual(
            generate.student_columns("synthetic.xlsx"),
            {"columns": ["Matricola", "Nome", "Misure Compensative"], "skip_rows": 0},
        )
        with self.assertRaises(HTTPException):
            generate.student_columns("../synthetic.xlsx")


if __name__ == "__main__":
    unittest.main()
