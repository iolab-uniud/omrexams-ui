from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import Response
import io
import logging
import os
import glob
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4
from pypdf import PdfReader, PdfWriter
from tinydb import TinyDB, Query, where
from api import correct as correction_api
from schemas.manual import (
    AssignPageRequest, CompleteManualReviewRequest, ForceAnswerRequest, ForceAnswersRequest,
    RotateScanRequest, ScanAnalysisRequest,
)
from omrexams.mark import custom_correction
from services import scan_assignment, scan_ranges
from services.scan_inspection import list_inspection_pages
from state.manager import TaskCancelled, task_manager

router = APIRouter()
DATA_DIR = os.environ.get("DATA_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data")))
LOW_ANSWER_COVERAGE = 0.60
read_page_range = scan_ranges.read_page_range
logger = logging.getLogger("omrexams")

def _find_exam(db, student_id):
    exams = db.table("exams")
    field = Query().student_id
    exam = exams.get(field == student_id)
    if exam is None:
        exam = exams.get(field.test(lambda value: type(value) is int and str(value) == student_id))
    if exam is None:
        raise HTTPException(status_code=404, detail="Studente non trovato in exams")
    return exam

def _data_filename(working_dir):
    folder = Path(DATA_DIR) / working_dir
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail="Cartella di lavoro non trovata.")
    databases = sorted(path for path in folder.glob("*.json") if path.is_file())
    if not databases:
        raise HTTPException(status_code=404, detail="File JSON non trovato nella cartella di lavoro")
    return databases[0]

def _write_guard(working_dir):
    directory = os.path.realpath(os.path.join(DATA_DIR, working_dir))

    @contextmanager
    def guard():
        with correction_api.jobs_lock:
            if any(
                task.get("kind") == "correct" and task.get("working_dir") == directory and not task["completed"]
                for task in list(task_manager.tasks.values())
            ):
                raise scan_ranges.StoreBlocked()
            yield
    return guard

def _page_rows(working_dir, students=None):
    return scan_ranges.ensure_rows(
        _data_filename(working_dir), Path(DATA_DIR) / working_dir / "sorted",
        students=students, reader=read_page_range, guard=_write_guard(working_dir),
    )

def _student_scan_records(working_dir, student_id):
    sorted_dir = Path(DATA_DIR) / working_dir / "sorted"
    paths = sorted(
        (page, path) for (identity, page), path in scan_ranges.sorted_pages(sorted_dir).items()
        if identity == student_id
    )
    rows = _page_rows(working_dir, {student_id}) if paths else {}
    records = []
    for page, path in paths:
        row = rows.get((student_id, page)) or {"range": None, "error": "Intervallo domande non disponibile."}
        records.append({
            "page": page,
            "image": f"{path.name}?t={int(os.path.getmtime(path))}",
            "range": row["range"],
            "range_error": row["error"],
        })
    return records

def _infer_ranges(total_questions, rows):
    """Question range of unreadable pages, from the ranges of the readable ones around them."""
    readable = {page: row["range"] for page, row in rows.items()
                if row is not None and not row["error"] and row["range"]}
    bounds = {}
    for page in sorted(page for page, row in rows.items() if row is not None and row["error"]):
        before = [end for other, (_, end) in readable.items() if other < page]
        after = [start for other, (start, _) in readable.items() if other > page]
        bounds[page] = (max(before, default=0) + 1, min(after, default=total_questions + 1) - 1)
    # Adjacent unreadable pages share one region: their split cannot be told.
    return {
        page: [low, high] if low <= high and list(bounds.values()).count((low, high)) == 1 else None
        for page, (low, high) in bounds.items()
    }

def _page_issues(exam, pages, rows):
    """Pages missing from the numbering, questions no present page covers, unreadable pages."""
    if not pages:
        return {"missing_pages": [], "uncovered_questions": [], "unreadable_pages": []}
    gaps = [page for page in range(1, max(pages) + 1) if page not in pages]
    page_rows = [rows.get(page) for page in pages]
    uncovered = []
    # An unreadable range makes coverage unknowable: report only numbering gaps.
    if all(row is not None and not row["error"] for row in page_rows):
        covered = set()
        for row in page_rows:
            if row["range"]:
                covered.update(range(row["range"][0], row["range"][1] + 1))
        uncovered = [number for number in range(1, len(exam["questions"]) + 1) if number not in covered]
    inferred = _infer_ranges(len(exam["questions"]), {page: rows.get(page) for page in pages})
    unreadable = [{"page": page, "range": inferred[page]} for page in sorted(inferred)]
    return {"missing_pages": gaps, "uncovered_questions": uncovered, "unreadable_pages": unreadable}

def _unassigned_pages(working_dir):
    work_dir = Path(DATA_DIR) / working_dir
    if (work_dir / "inspection").is_symlink():
        return 0
    return len(list_inspection_pages(work_dir))

def _assigned_pages(db, student_id):
    if "assigned_pages" not in db.tables():
        return []
    return [
        row for row in db.table("assigned_pages").all()
        if str(row["student_id"]) == str(student_id)
    ]

def _sync_assigned_pages(working_dir, db, rows):
    """Backfill assignments written before assignment reviews were persisted."""
    work_dir = Path(DATA_DIR) / working_dir
    inspection = work_dir / "inspection"
    if not inspection.is_dir() or inspection.is_symlink():
        return
    table = db.table("assigned_pages")
    Assignment = Query()
    for manifest in inspection.glob("*/pages.json"):
        if manifest.is_symlink() or manifest.parent.is_symlink():
            continue
        for entry in __import__("json").loads(manifest.read_text(encoding="utf-8")):
            assigned = entry.get("assigned")
            if not assigned:
                continue
            existing = table.get(
                (Assignment.batch == entry["batch"]) & (Assignment.number == entry["number"])
            )
            if existing:
                continue
            student_id = str(assigned["student_id"])
            page = int(assigned["page"])
            range_row = rows.get((student_id, page)) if rows else None
            question_range = range_row.get("range") if range_row else None
            table.insert({
                "student_id": student_id,
                "page": page,
                "batch": entry["batch"],
                "number": entry["number"],
                "half": entry.get("half"),
                "range": question_range,
                "pending": True,
            })
            correction = db.table("correction").get(where("student_id") == student_id)
            if correction:
                correction["manual_reviewed"] = False
                db.table("correction").upsert(correction, where("student_id") == student_id)

def _review_metrics(exam, correction, issues=None, unassigned_pages=0, assignments=()):
    issues = issues or {"missing_pages": [], "uncovered_questions": [], "unreadable_pages": []}
    pending = [assignment for assignment in assignments if assignment.get("pending")]
    base = {**issues, "unassigned_pages": unassigned_pages, "assigned_pages": pending}
    page_reasons = []
    if pending:
        page_reasons.append("assigned_pages")
    if issues["missing_pages"] or issues["uncovered_questions"]:
        page_reasons.append("missing_pages")
    if issues["unreadable_pages"]:
        page_reasons.append("unreadable_pages")
    if not correction:
        return {
            **base,
            "needs_review": True,
            "reasons": ["missing_correction", *page_reasons],
            "marked_questions": 0,
            "answer_coverage": 0.0,
        }

    question_count = len(exam["questions"])
    answers = correction.get("given_answers")
    complete_answers = isinstance(answers, list) and len(answers) == question_count
    marked_questions = sum(bool(answer) for answer in answers) if complete_answers else 0
    answer_coverage = marked_questions / question_count if question_count and complete_answers else 0.0
    reasons = list(page_reasons)
    if any(correction.get("doubtful", [])):
        reasons.append("doubtful_answers")
    if correction.get("unread_questions"):
        reasons.append("unread_questions")
    if (complete_answers and marked_questions > 0 and question_count
            and answer_coverage <= LOW_ANSWER_COVERAGE):
        reasons.append("low_answer_coverage")
    manually_reviewed = bool(correction.get("manual_reviewed"))

    return {
        **base,
        "needs_review": bool(reasons) and not manually_reviewed,
        "reasons": reasons,
        "marked_questions": marked_questions,
        "answer_coverage": answer_coverage,
        "manual_reviewed": manually_reviewed,
    }

@router.get("/scans")
async def get_scans(working_dir: str):
    scans_dir = os.path.join(DATA_DIR, working_dir, "scans")
    if not os.path.exists(scans_dir):
        return {"scans": []}
    files = glob.glob(os.path.join(scans_dir, "*.pdf"))
    return {"scans": [os.path.basename(f) for f in files]}

@router.get("/corrected")
async def get_corrected(working_dir: str):
    corrected_dir = os.path.join(DATA_DIR, working_dir, "corrected")
    if not os.path.exists(corrected_dir):
        return {"corrected": []}
    files = glob.glob(os.path.join(corrected_dir, "*.pdf"))
    return {"corrected": [os.path.basename(f) for f in files]}

@router.get("/corrected_mapping")
async def get_corrected_mapping(working_dir: str, pdf_name: str):
    import json
    json_path = os.path.join(DATA_DIR, working_dir, "corrected", "sidecar", pdf_name + ".json")
    if not os.path.exists(json_path):
        raise HTTPException(status_code=404, detail="Mapping JSON non trovato per questo PDF")
    with open(json_path, "r") as f:
        sidecar = json.load(f)
    if sidecar.get("version") == 2:
        return {"mapping": sidecar["mapping"]}

    # Older indices grouped every hyphenated ID under its first segment.
    mapping = sidecar
    folder = os.path.join(DATA_DIR, working_dir)
    databases = glob.glob(os.path.join(folder, "*.json"))
    if databases:
        with TinyDB(databases[0]) as db:
            for exam in db.table("exams").all():
                identity = str(exam["student_id"])
                prefix, separator, _ = identity.partition("-")
                if separator and prefix in mapping and identity not in mapping:
                    raise HTTPException(
                        status_code=409,
                        detail="L'indice di questo PDF può contenere matricole troncate. "
                               "Rigenera il PDF con la correzione automatica prima di usarlo per la verifica.",
                    )
    return {"mapping": mapping}

@router.get("/corrected_page")
def get_corrected_page(working_dir: str, pdf_name: str, page: int):
    root = Path(DATA_DIR).resolve()
    work_dir = (root / working_dir).resolve()
    if work_dir == root or not work_dir.is_relative_to(root) or Path(pdf_name).name != pdf_name:
        raise HTTPException(status_code=404, detail="PDF corretto non trovato.")
    corrected_dir = (work_dir / "corrected").resolve()
    pdf_path = (corrected_dir / pdf_name).resolve()
    if (not corrected_dir.is_relative_to(work_dir) or pdf_path.parent != corrected_dir
            or pdf_path.suffix.lower() != ".pdf" or not pdf_path.is_file()):
        raise HTTPException(status_code=404, detail="PDF corretto non trovato.")
    with pdf_path.open("rb") as source:
        reader = PdfReader(source)
        if page < 1 or page > len(reader.pages):
            raise HTTPException(status_code=404, detail="Pagina del PDF non trovata.")
        writer = PdfWriter()
        writer.add_page(reader.pages[page - 1])
        output = io.BytesIO()
        writer.write(output)
    return Response(
        output.getvalue(), media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="pagina-corretta.pdf"', "Cache-Control": "no-store"},
    )

@router.get("/missing")
async def get_missing(working_dir: str):
    data_filename = _data_filename(working_dir)
    sorted_dir = Path(DATA_DIR) / working_dir / "sorted"
    scan_files = scan_ranges.sorted_pages(sorted_dir)
    pages_by_student = {}
    for (identity, page), path in scan_files.items():
        pages_by_student.setdefault(identity, {})[page] = path
    unassigned_pages = _unassigned_pages(working_dir)

    unsorted_students = []
    missing_students = []
    stale = scan_ranges.stale_pages(data_filename, sorted_dir)
    rows = {} if stale else scan_ranges.load_rows(data_filename)
    with TinyDB(data_filename) as db:
        if not stale:
            _sync_assigned_pages(working_dir, db, rows)
        corrections = {row["student_id"]: row for row in db.table("correction").all()}
        for exam in db.table("exams").all():
            student_id = str(exam['student_id'])
            pages = pages_by_student.get(student_id)
            if not pages:
                unsorted_students.append({
                    "student_id": student_id,
                    "fullname": exam.get("fullname") or "",
                })
                continue
            if stale:
                continue
            student_rows = {page: rows.get((student_id, page)) for page in pages}
            review = _review_metrics(
                exam, corrections.get(student_id), _page_issues(exam, pages, student_rows), unassigned_pages,
                _assigned_pages(db, student_id),
            )
            if review["needs_review"]:
                missing_students.append({
                    "student_id": student_id,
                    "images": [
                        f"{pages[number].name}?t={int(os.path.getmtime(pages[number]))}"
                        for number in sorted(pages)
                    ],
                    "is_doubtful": "doubtful_answers" in review["reasons"],
                    **review,
                })

    return {
        "missing": missing_students,
        "unsorted": unsorted_students,
        "unassigned_pages": unassigned_pages,
        "analysis_required": bool(stale),
        "pending_pages": len(stale),
    }

@router.get("/student_data")
async def get_student_data(working_dir: str, student_id: str):
    data_filename = _data_filename(working_dir)
    # Reading page ranges may rewrite the exam JSON, so do it before opening it.
    scan_pages = _student_scan_records(working_dir, student_id)

    with TinyDB(data_filename) as db:
        Correction = Query()
        cached_rows = scan_ranges.load_rows(data_filename)
        _sync_assigned_pages(working_dir, db, cached_rows)
        exam = _find_exam(db, student_id)
        correction = db.table('correction').get(Correction.student_id == student_id)
        
        answers_status = []
        if correction:
            doubtful_arr = correction.get('doubtful', [])
            for i, (q, reference_correct, given) in enumerate(zip(exam['questions'], correction['correct_answers'], correction['given_answers'])): 
                q_size = len(q[3])
                marked = set(given)
                correct = set(reference_correct) & set(given)
                missing = set(reference_correct) - set(given)
                wrong = set(given) - set(reference_correct)
                c = custom_correction(correct, marked, missing, wrong, q_size) 
                is_doubtful = doubtful_arr[i] if i < len(doubtful_arr) else False
                answers_status.append({
                    "question": i + 1,
                    "file": q[0],
                    "marking": float(c[0]),
                    "correct_ref": list(reference_correct),
                    "marked": list(marked),
                    "recognized": list(correction.get("recognized_answers", correction["given_answers"])[i]),
                    "correct": list(correct),
                    "missing": list(missing),
                    "wrong": list(wrong),
                    "is_doubtful": is_doubtful
                })
        else:
            for i, q in enumerate(exam['questions']):
                answers_status.append({
                    "question": i + 1,
                    "file": q[0],
                    "marking": 0,
                    "correct_ref": list(exam['answers'][i]),
                    "marked": [],
                    "recognized": [],
                    "correct": [],
                    "missing": list(exam['answers'][i]),
                    "wrong": [],
                    "is_doubtful": False
                })
                
        page_rows = {record["page"]: {"range": record["range"], "error": record["range_error"]}
                     for record in scan_pages}
        inferred = _infer_ranges(len(exam["questions"]), page_rows)
        for record in scan_pages:
            record["inferred_range"] = inferred.get(record["page"])
        return {
            "student_id": student_id,
            "exam_data": exam,
            "correction_data": correction,
            "answers_status": answers_status,
            "images": [page["image"] for page in scan_pages],
            "pages": scan_pages,
            "review": _review_metrics(
                exam, correction, _page_issues(exam, page_rows, page_rows), _unassigned_pages(working_dir),
                _assigned_pages(db, student_id),
            ),
        }

@router.post("/force_answer")
async def force_answer(req: ForceAnswerRequest):
    jsons = [f for f in os.listdir(os.path.join(DATA_DIR, req.working_dir)) if f.endswith('.json')]
    if not jsons:
        raise HTTPException(status_code=404, detail="File JSON non trovato nella cartella di lavoro")
    data_filename = os.path.join(DATA_DIR, req.working_dir, jsons[0])
    with TinyDB(data_filename) as db:
        Exam = Query()
        
        exam = _find_exam(db, req.student_id)
            
        correction = db.table('correction').get(Exam.student_id == req.student_id)
        if not correction:
            correction = { 
                'student_id': req.student_id, 
                'correct_answers': [list(ans) for ans in exam['answers']],
                'given_answers': [[] for _ in exam['answers']] 
            }
            
        try:
            new_given = list(req.given_answers.upper())
            
            question_size = len(exam['questions'][req.question - 1][3])
            new_given_order = [ord(answer) - ord('A') for answer in new_given]
            
            if any(o not in range(question_size) for o in new_given_order):
                raise HTTPException(status_code=400, detail=f"La domanda ammette risposte da A a {chr(question_size - 1 + ord('A'))}")
                
            pending_sources = [
                assignment for assignment in _assigned_pages(db, req.student_id)
                if assignment.get("pending") and assignment.get("range")
                and assignment["range"][0] <= req.question <= assignment["range"][1]
            ]
            for assignment in pending_sources:
                inspection = db.table("inspection_answers")
                Source = Query()
                source = ((Source.batch == assignment["batch"])
                          & (Source.number == assignment["number"])
                          & (Source.half == assignment.get("half")))
                existing = inspection.get(source)
                if existing and str(existing["student_id"]) != req.student_id:
                    raise HTTPException(status_code=409, detail="La pagina attribuita è già imputata a un altro studente.")
                answers = dict(existing.get("answers", {})) if existing else {}
                answers[str(req.question)] = req.given_answers.upper()
                inspection.upsert({
                    "student_id": req.student_id,
                    "half": assignment.get("half"),
                    "batch": assignment["batch"],
                    "number": assignment["number"],
                    "answers": answers,
                    "revision": uuid4().hex,
                }, source)

            if 'recognized_answers' not in correction:
                correction['recognized_answers'] = [
                    list(answer) for answer in correction['given_answers']
                ]
            correction['given_answers'][req.question - 1] = new_given
            correction['manual_reviewed'] = False
            doubtful = correction.get('doubtful')
            if isinstance(doubtful, list) and len(doubtful) >= req.question:
                doubtful[req.question - 1] = False
            if req.question in correction.get('unread_questions', []):
                correction['unread_questions'].remove(req.question)
            db.table('correction').upsert(correction, where('student_id') == req.student_id)
            return {"status": "success", "message": f"Risposte per la domanda {req.question} aggiornate a {new_given}"}
            
        except IndexError:
            raise HTTPException(status_code=400, detail=f"La domanda {req.question} non esiste per questo studente")

@router.post("/force_answers")
async def force_answers(req: ForceAnswersRequest):
    jsons = [f for f in os.listdir(os.path.join(DATA_DIR, req.working_dir)) if f.endswith('.json')]
    if not jsons:
        raise HTTPException(status_code=404, detail="File JSON non trovato nella cartella di lavoro")
    data_filename = os.path.join(DATA_DIR, req.working_dir, jsons[0])
    with TinyDB(data_filename) as db:
        Exam = Query()
        
        exam = _find_exam(db, req.student_id)
            
        correction = db.table('correction').get(Exam.student_id == req.student_id)
        if not correction:
            correction = { 
                'student_id': req.student_id, 
                'correct_answers': [list(ans) for ans in exam['answers']],
                'given_answers': [[] for _ in exam['answers']] 
            }
            
        if len(req.answers_list) != len(exam['questions']):
            raise HTTPException(status_code=400, detail="Il numero di risposte fornite non coincide con le domande dell'esame")
            
        if 'recognized_answers' not in correction:
            correction['recognized_answers'] = [
                list(answer) for answer in correction['given_answers']
            ]
        for i, given_ans in enumerate(req.answers_list):
            new_given = list(given_ans.upper())
            question_size = len(exam['questions'][i][3])
            new_given_order = [ord(answer) - ord('A') for answer in new_given]
            if any(o not in range(question_size) for o in new_given_order):
                raise HTTPException(status_code=400, detail=f"La domanda {i+1} ammette risposte da A a {chr(question_size - 1 + ord('A'))}")
            correction['given_answers'][i] = new_given
        if 'unread_questions' in correction:
            correction['unread_questions'] = []
        db.table('correction').upsert(correction, where('student_id') == req.student_id)
        return {"status": "success"}

@router.post("/complete_review")
async def complete_review(req: CompleteManualReviewRequest):
    jsons = [f for f in os.listdir(os.path.join(DATA_DIR, req.working_dir)) if f.endswith('.json')]
    if not jsons:
        raise HTTPException(status_code=404, detail="File JSON non trovato nella cartella di lavoro")
    data_filename = os.path.join(DATA_DIR, req.working_dir, jsons[0])
    with TinyDB(data_filename) as db:
        exam = _find_exam(db, req.student_id)
        table = db.table('correction')
        correction = table.get(where('student_id') == req.student_id)
        if not correction:
            correction = {
                'student_id': req.student_id,
                'correct_answers': [list(answer) for answer in exam['answers']],
                'given_answers': [[] for _ in exam['answers']],
            }
        correction['manual_reviewed'] = True
        table.upsert(correction, where('student_id') == req.student_id)
        assignments = db.table("assigned_pages")
        Assignment = Query()
        assignments.update({"pending": False}, Assignment.student_id == req.student_id)
        return {
            "status": "success",
            "review": _review_metrics(exam, correction, assignments=_assigned_pages(db, req.student_id)),
        }

@router.post("/rotate_scan")
async def rotate_scan(req: RotateScanRequest):
    root = Path(DATA_DIR).resolve()
    work_dir = (root / req.working_dir).resolve()
    sorted_dir = (work_dir / "sorted").resolve()
    if (work_dir == root or not work_dir.is_relative_to(root)
            or sorted_dir.parent != work_dir):
        raise HTTPException(status_code=404, detail="Cartella di lavoro non valida.")

    matching = [
        path for path in sorted_dir.glob("*.png")
        if path.name.rpartition("-")[0] == req.student_id
        and path.stem.rpartition("-")[2] == str(req.page)
    ]
    if len(matching) != 1:
        raise HTTPException(status_code=404, detail="Pagina da ruotare non trovata.")

    import cv2
    image_path = matching[0]
    image = cv2.imread(str(image_path))
    if image is None:
        raise HTTPException(status_code=422, detail="Immagine della pagina non leggibile.")
    rotated = cv2.rotate(image, cv2.ROTATE_180)
    with tempfile.NamedTemporaryFile(
        dir=sorted_dir, prefix=".rotate-", suffix=".png", delete=False,
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        if not cv2.imwrite(str(temporary_path), rotated):
            raise HTTPException(status_code=500, detail="Impossibile salvare la pagina ruotata.")
        os.replace(temporary_path, image_path)
    finally:
        temporary_path.unlink(missing_ok=True)

    try:
        _page_rows(req.working_dir, {req.student_id})
    except Exception:
        # The rotation is saved; the outdated cache row is refreshed on next read.
        logger.exception("Impossibile aggiornare l'intervallo della pagina ruotata")

    return {
        "status": "success",
        "page": req.page,
        "image": f"{image_path.name}?t={int(image_path.stat().st_mtime)}",
    }

PREVIEW_RESOLUTION = 120

def _work_dir(working_dir):
    root = Path(DATA_DIR).resolve()
    work_dir = (root / working_dir).resolve()
    if work_dir == root or not work_dir.is_relative_to(root) or not work_dir.is_dir():
        raise HTTPException(status_code=404, detail="Cartella di lavoro non trovata.")
    return work_dir

def _unassigned_entries(working_dir):
    work_dir = _work_dir(working_dir)
    if (work_dir / "inspection").is_symlink():
        return []
    return list_inspection_pages(work_dir)

def _find_unassigned(working_dir, batch, number):
    try:
        return scan_assignment.find_entry(_work_dir(working_dir), batch, number)
    except scan_assignment.AssignmentError as error:
        raise HTTPException(status_code=error.status, detail=str(error)) from error

@router.get("/unassigned")
def get_unassigned(working_dir: str):
    database = _data_filename(working_dir)
    return {"pages": [
        {
            **{key: entry[key] for key in ("batch", "number", "filename", "page", "half")},
            "suggested_student": scan_assignment.suggested_student(database, entry),
        }
        for entry in _unassigned_entries(working_dir)
    ]}

@router.get("/unassigned_preview")
def get_unassigned_preview(working_dir: str, batch: UUID, number: int):
    import cv2

    *_, pdf = _find_unassigned(working_dir, batch, number)
    ok, encoded = cv2.imencode(".png", scan_assignment.render_page_image(pdf, PREVIEW_RESOLUTION))
    if not ok:
        raise HTTPException(status_code=500, detail="Impossibile generare l'anteprima della pagina.")
    return Response(
        encoded.tobytes(), media_type="image/png", headers={"Cache-Control": "private, max-age=3600"},
    )

@router.get("/assign_candidates")
def get_assign_candidates(working_dir: str, student_id: str):
    database = _data_filename(working_dir)
    with TinyDB(database, access_mode="r") as db:
        exam = _find_exam(db, student_id)
    sorted_pages = scan_ranges.sorted_pages(_work_dir(working_dir) / "sorted")
    present = sorted(page for identity, page in sorted_pages if identity == student_id)
    upper = max(max((page for _, page in sorted_pages), default=0), max(present, default=0))
    rows = _page_rows(working_dir, {student_id}) if present else {}
    page_rows = {page: rows.get((student_id, page)) for page in present}
    candidates = [page for page in range(1, upper + 1) if page not in present]
    inferred_rows = dict(page_rows)
    inferred_rows.update({page: {"range": None, "error": "missing"} for page in candidates})
    candidate_ranges = _infer_ranges(len(exam["questions"]), inferred_rows)
    return {
        "student_id": student_id,
        "fullname": exam.get("fullname") or "",
        "present": present,
        "candidates": candidates,
        "candidate_ranges": {str(page): candidate_ranges.get(page) for page in candidates},
        "uncovered_questions": _page_issues(exam, page_rows, page_rows)["uncovered_questions"],
        "question_count": len(exam["questions"]),
    }

@router.post("/assign_page")
def assign_page(req: AssignPageRequest):
    if not scan_assignment.STUDENT_ID.fullmatch(req.student_id) or req.page < 1:
        raise HTTPException(status_code=400, detail="Matricola o numero di pagina non validi.")
    work_dir = _work_dir(req.working_dir)
    database = _data_filename(req.working_dir)
    directory = os.path.realpath(work_dir)
    with TinyDB(database, access_mode="r") as db:
        exam = _find_exam(db, req.student_id)
    with correction_api.jobs_lock:
        if any(
            task.get("kind") == "correct" and task.get("working_dir") == directory and not task["completed"]
            for task in list(task_manager.tasks.values())
        ):
            raise HTTPException(status_code=409, detail="Attendere la fine della correzione in corso.")
        try:
            _, _, source_entry, _ = scan_assignment.find_entry(work_dir, req.batch, req.number)
            half = source_entry.get("half")
            target = scan_assignment.assign(
                work_dir, database, req.batch, req.number, req.student_id, req.page, rotate=req.rotate,
            )
        except scan_assignment.AssignmentError as error:
            raise HTTPException(status_code=error.status, detail=str(error)) from error

        read = read_page_range(target)
        question_range = read.get("range")
        if not question_range:
            existing = {
                page: row for (identity, page), row in {
                    key: {
                        "range": value.get("range"),
                        "error": value.get("error"),
                    }
                    for key, value in scan_ranges.load_rows(database).items()
                }.items()
                if identity == req.student_id
            }
            existing[req.page] = {"range": None, "error": "assigned"}
            question_range = _infer_ranges(len(exam["questions"]), existing).get(req.page)

        with TinyDB(database) as db:
            Assignment = Query()
            db.table("assigned_pages").upsert({
                "student_id": req.student_id,
                "page": req.page,
                "batch": str(req.batch),
                "number": req.number,
                "half": half,
                "range": question_range,
                "pending": True,
            }, (Assignment.batch == str(req.batch)) & (Assignment.number == req.number))
            correction = db.table("correction").get(where("student_id") == req.student_id)
            if correction:
                correction["manual_reviewed"] = False
                db.table("correction").upsert(correction, where("student_id") == req.student_id)

    try:
        _page_rows(req.working_dir, {req.student_id})
    except Exception:
        logger.exception("Impossibile aggiornare la cache della pagina attribuita")
    return {"status": "success", "student_id": req.student_id, "page": req.page, "image": target.name}

def run_scan_analysis(task_id, working_dir):
    def progress(current, total, message):
        task_manager.check_cancelled(task_id)
        task_manager.update_task(task_id, current, total, message)

    try:
        task_manager.check_cancelled(task_id)
        results, stored = scan_ranges.refresh(
            _data_filename(working_dir), Path(DATA_DIR) / working_dir / "sorted",
            reader=read_page_range, progress=progress, guard=_write_guard(working_dir),
        )
        if not stored:
            raise RuntimeError("Correzione in corso: ripetere l'analisi al termine.")
        task_manager.complete_task(task_id, {"pages": len(results)})
    except TaskCancelled:
        task_manager.get_task(task_id).update(
            status="Cancelled", completed=True, message="Analisi interrotta dall'utente.",
        )
    except Exception as exc:
        logger.exception("Errore nell'analisi delle pagine smistate")
        task_manager.fail_task(task_id, str(exc))

@router.post("/scan_analysis")
def start_scan_analysis(req: ScanAnalysisRequest, background_tasks: BackgroundTasks):
    _data_filename(req.working_dir)
    directory = os.path.realpath(os.path.join(DATA_DIR, req.working_dir))
    with correction_api.jobs_lock:
        active = next((
            task_id for task_id, task in list(task_manager.tasks.items())
            if task.get("kind") == "scan_analysis" and task.get("working_dir") == directory
            and not task["completed"]
        ), None)
        if active:
            return {"task_id": active}
        task_id = task_manager.create_task()
        task_manager.get_task(task_id).update(kind="scan_analysis", working_dir=directory)
    background_tasks.add_task(run_scan_analysis, task_id, req.working_dir)
    return {"task_id": task_id}

@router.get("/scan_analysis/{task_id}")
def scan_analysis_status(task_id: str):
    task = task_manager.get_task(task_id)
    if task is None or task.get("kind") != "scan_analysis":
        raise HTTPException(status_code=404, detail="Analisi non trovata.")
    return task

@router.post("/scan_analysis/{task_id}/cancel")
def cancel_scan_analysis(task_id: str):
    task = task_manager.get_task(task_id)
    if task is None or task.get("kind") != "scan_analysis":
        raise HTTPException(status_code=404, detail="Analisi non trovata.")
    return {"cancelled": task_manager.request_cancel(task_id)}
