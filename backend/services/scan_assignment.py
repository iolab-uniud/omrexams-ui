import io
import json
import os
import re
import tempfile
from pathlib import Path

import cv2
from pypdf import PdfReader
from tinydb import Query, TinyDB

A3_POINTS = (841.89, 1190.55)
DEFAULT_RESOLUTION = 300
STUDENT_ID = re.compile(r"[0-9A-Za-z-]+")


class AssignmentError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def find_entry(work_dir, batch, number):
    manifest = Path(work_dir) / "inspection" / str(batch) / "pages.json"
    if manifest.is_symlink() or manifest.parent.is_symlink() or not manifest.is_file():
        raise AssignmentError(404, "Pagina da attribuire non trovata.")
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    entry = next((item for item in entries if item["number"] == number), None)
    pdf = manifest.parent / f"{number}.pdf"
    if entry is None or entry.get("assigned") or number < 1 or pdf.is_symlink() or not pdf.is_file():
        raise AssignmentError(404, "Pagina da attribuire non trovata.")
    return manifest, entries, entry, pdf


def resolution_for(pdf, half):
    """Resolution of the embedded scan, as the sorting phase derives it."""
    with Path(pdf).open("rb") as stream:
        page = PdfReader(stream).pages[0]
        sheet = A3_POINTS if half is not None else (float(page.mediabox.width), float(page.mediabox.height))
        try:
            resources = page["/Resources"]["/XObject"].get_object()
            images = [item.get_object() for item in resources.values()
                      if item.get_object()["/Subtype"] == "/Image"]
            pixels = sorted((float(images[0]["/Width"]), float(images[0]["/Height"])))
        except (KeyError, IndexError, TypeError):
            return DEFAULT_RESOLUTION
    points = sorted(sheet)
    return round(sum(pixel / (size / 72.0) for pixel, size in zip(pixels, points)) / 2.0)


def render_page_image(pdf, resolution):
    from omrexams.sort import Sort

    return Sort.render_page(io.BytesIO(Path(pdf).read_bytes()), resolution)


def _check_student(database, student_id, entry, batch, number):
    with TinyDB(database, access_mode="r") as db:
        exists = any(str(exam["student_id"]) == student_id for exam in db.table("exams").all())
        if not exists:
            raise AssignmentError(404, "Matricola non presente nel database dell'esame.")
        if "inspection_answers" in db.tables():
            row = Query()
            existing = db.table("inspection_answers").get(
                (row.batch == str(batch)) & (row.number == number) & (row.half == entry.get("half"))
            )
            if existing and existing["student_id"] != student_id:
                raise AssignmentError(
                    409, f"Questa scansione ha già risposte imputate per la matricola {existing['student_id']}.",
                )


def suggested_student(database, entry):
    with TinyDB(database, access_mode="r") as db:
        if "inspection_answers" not in db.tables():
            return None
        row = Query()
        existing = db.table("inspection_answers").get(
            (row.batch == entry["batch"]) & (row.number == entry["number"]) & (row.half == entry.get("half"))
        )
    return existing["student_id"] if existing else None


def _replace_atomically(path, write):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".assign-", suffix=path.suffix, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        write(temporary_path)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def assign(work_dir, database, batch, number, student_id, page, *, rotate=False, renderer=None):
    """Save an unassigned scan as `student-page.png` in sorted/ and mark it assigned."""
    work_dir = Path(work_dir)
    manifest, entries, entry, pdf = find_entry(work_dir, batch, number)
    if not STUDENT_ID.fullmatch(student_id) or page < 1:
        raise AssignmentError(400, "Matricola o numero di pagina non validi.")
    _check_student(database, student_id, entry, batch, number)

    sorted_dir = work_dir / "sorted"
    if sorted_dir.is_symlink():
        raise AssignmentError(400, "La cartella delle pagine smistate non può essere un collegamento simbolico.")
    sorted_dir.mkdir(exist_ok=True)
    target = sorted_dir / f"{student_id}-{page}.png"
    if target.exists():
        raise AssignmentError(409, f"La pagina {page} della matricola {student_id} è già stata smistata.")

    image = (renderer or render_page_image)(pdf, resolution_for(pdf, entry.get("half")))
    if rotate:
        image = cv2.rotate(image, cv2.ROTATE_180)

    def write_image(path):
        if not cv2.imwrite(str(path), image):
            raise AssignmentError(500, "Impossibile salvare la pagina attribuita.")

    _replace_atomically(target, write_image)
    entry["assigned"] = {"student_id": student_id, "page": page}
    try:
        _replace_atomically(manifest, lambda path: path.write_text(json.dumps(entries), encoding="utf-8"))
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return target
