import os
import glob
import logging
from pathlib import Path
from typing import Annotated
from uuid import uuid4
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile
from fastapi import APIRouter, HTTPException, Query as QueryParam
from xlrd import XLRDError
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from tinydb import TinyDB, Query
import pandas as pd
from tabulate import tabulate

from schemas.mark import CalculateRequest, FillGradeRosterRequest, ReportRequest
from omrexams.mark import Mark, custom_correction, configurable_correction
from services.grade_roster import fill_grade_roster, read_student_groups
from services.grading_formula import compile_grading_formula
from services.variant_difficulty import DEFAULT_GAP_PP, academic_start_year, variant_difficulty

router = APIRouter()
logger = logging.getLogger(__name__)
DATA_DIR = os.environ.get("DATA_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data")))

def grading_database(working_dir):
    root = Path(DATA_DIR).resolve()
    folder = (root / working_dir).resolve()
    if folder.parent != root or not folder.is_dir():
        raise HTTPException(status_code=404, detail="Cartella di lavoro non trovata")
    json_files = list(folder.glob("*.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Datafile JSON non trovato")
    return json_files[0]


def workbook_paths(working_dir, outputfile):
    database = grading_database(working_dir)
    folder = database.parent
    output = folder / outputfile
    if (output.name != outputfile or "\\" in outputfile or output.suffix.lower() != ".xlsx"
            or output.resolve().parent != folder or output.is_symlink()):
        raise HTTPException(status_code=400, detail="Indica un nome file con estensione .xlsx, senza percorso.")
    return database, output

def student_workbook(filename, *, allow_xls=False):
    root = (Path(DATA_DIR) / "students").resolve()
    roster = root / filename
    extensions = {".xls", ".xlsx"} if allow_xls else {".xlsx"}
    if (roster.name != filename or "\\" in filename or roster.suffix.lower() not in extensions
            or roster.resolve().parent != root or roster.is_symlink() or not roster.is_file()):
        formats = ".xls o .xlsx" if allow_xls else ".xlsx"
        raise HTTPException(status_code=400, detail=f"Seleziona un elenco studenti {formats} disponibile.")
    return roster


@router.get("/variant_difficulty")
def get_variant_difficulty(
    working_dir: str,
    delta_pp: Annotated[float, QueryParam(ge=0, le=100)] = DEFAULT_GAP_PP,
    students_file: str = "",
    course_header: Annotated[str, QueryParam(max_length=128)] = "Corso di studio",
    sheet: Annotated[str, QueryParam(max_length=31)] = "",
    id_header: Annotated[str, QueryParam(max_length=128)] = "",
    cohort_header: Annotated[str, QueryParam(max_length=128)] = "",
    academic_year: Annotated[str, QueryParam(max_length=16)] = "",
    logistic: bool = False,
):
    database = grading_database(working_dir)
    groups = {}
    course_header, cohort_header = course_header.strip(), cohort_header.strip()
    if logistic and not (students_file and course_header and cohort_header):
        raise HTTPException(status_code=422, detail="Per il confronto logistico servono un elenco studenti e le colonne del corso e della coorte.")
    reference_year = None
    if students_file:
        if not (course_header or cohort_header):
            raise HTTPException(status_code=400, detail="Indica almeno l’intestazione del corso o della coorte.")
        if cohort_header:
            reference_year = academic_start_year(academic_year)
            if reference_year is None:
                raise HTTPException(status_code=422, detail="Indica un anno accademico di riferimento valido, ad es. 2026/2027.")
        roster = student_workbook(students_file, allow_xls=True)
        try:
            groups = read_student_groups(roster, course_header, cohort_header, sheet.strip(), id_header.strip())
        except (ValueError, BadZipFile, InvalidFileException, ParseError, OSError, XLRDError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    dimensions = tuple(field for field, header in (("course", course_header), ("cohort", cohort_header))
                       if students_file and header)
    return variant_difficulty(database, Path(DATA_DIR) / "questions", delta_pp, groups, dimensions,
                              reference_year=reference_year, logistic=logistic)

@router.get("/saved_workbooks")
def get_saved_workbooks(working_dir: str):
    folder = grading_database(working_dir).parent
    files = sorted(
        ((path.stat().st_mtime_ns, path) for path in folder.iterdir()
         if path.suffix.lower() == ".xlsx" and not path.is_symlink() and path.is_file()
         and not path.name.startswith("~$")),
        reverse=True,
    )
    saved = {"grades": None, "report": None, "files": [path.name for _, path in files]}
    for _, path in files:
        try:
            workbook = load_workbook(path, read_only=True)
            try:
                sheet = workbook.sheetnames[0] if workbook.sheetnames else None
            finally:
                workbook.close()
        except (BadZipFile, InvalidFileException, OSError, ParseError, KeyError) as exc:
            logger.warning("Excel non leggibile (%s): %s", path, exc)
            continue
        kind = {"Voti": "grades", "Report": "report"}.get(sheet)
        if kind is not None and saved[kind] is None:
            saved[kind] = {"file": path.name}
        if saved["grades"] and saved["report"]:
            break
    return saved

@router.post("/fill_grade_roster")
def export_grade_roster(req: FillGradeRosterRequest):
    _, grades_path = workbook_paths(req.working_dir, req.grades_file)
    if not grades_path.is_file():
        raise HTTPException(status_code=404, detail="File voti non trovato.")
    roster = student_workbook(req.students_file)
    if not req.grade_header.strip():
        raise HTTPException(status_code=400, detail="Indica il nome della colonna del voto.")
    destination = grades_path.parent / f"elenco-voti-30-{uuid4().hex[:12]}.xlsx"
    try:
        result = fill_grade_roster(grades_path, roster, destination,
                                   req.id_header.strip(), req.sheet.strip(), req.grade_header.strip())
    except (ValueError, BadZipFile, InvalidFileException, ParseError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OSError as exc:
        logger.exception("Esportazione voti nell’elenco studenti non riuscita")
        raise HTTPException(status_code=500, detail="Impossibile salvare o rileggere il file Excel.") from exc
    return {"file": destination.name, **result}

@router.get("/questions_list")
async def get_questions_list(working_dir: str):
    work_dir = os.path.join(DATA_DIR, working_dir)
    json_files = glob.glob(os.path.join(work_dir, "*.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Datafile JSON non trovato")
    data_filename = json_files[0]
        
    questions = set()
    with TinyDB(data_filename) as db:
        for e in db.table('exams'):
            for q in e['questions']:
                questions.add((q[0], q[1]))
                
    return {"questions": [{"file": q[0], "index": q[1]} for q in sorted(list(questions))]}

@router.post("/calculate")
async def calculate_mark(req: CalculateRequest):
    data_filename, output_filename = workbook_paths(req.working_dir, req.outputfile)
    try:
        marker = Mark(data_filename, output_filename)
        if req.python_formula is not None:
            if req.use_custom_weights:
                raise ValueError("Seleziona un solo metodo di calcolo.")
            marking_func = compile_grading_formula(req.python_formula)
        elif req.use_custom_weights:
            marking_func = configurable_correction(req.weight_correct, req.weight_wrong, req.weight_missing)
        else:
            marking_func = custom_correction
        marker.mark(marking_function=marking_func, include_missing=True)
        return {"status": "success", "message": "Calcolo dei voti completato", "file": req.outputfile, "path": str(output_filename.parent)}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/report")
async def generate_report(req: ReportRequest):
    data_filename, output_filename = workbook_paths(req.working_dir, req.outputfile)
        
    try:
        with TinyDB(data_filename) as db:
            df = pd.DataFrame()
            Exam = Query()
            for exam in db.table('correction').all():
                e = db.table('exams').get(Exam.student_id == exam['student_id'])
                correct_answers = list(map(set, exam['correct_answers']))
                given_answers = list(map(set, exam['given_answers']))
                question_size = list(map(lambda q: len(q[3]), e['questions']))
                for i in range(len(correct_answers)):
                    correct, missing, wrong = correct_answers[i] & given_answers[i], correct_answers[i] - given_answers[i], given_answers[i] - correct_answers[i]
                    df = pd.concat([df, pd.DataFrame([{ 'filename': e['questions'][i][0], 'question': e['questions'][i][1], 'correct_ratio': len(correct) / len(correct_answers[i]), 'missing_ratio': len(missing) / len(correct_answers[i]), 'wrong_ratio': len(wrong) / len(correct_answers[i]), 'options': question_size[i], 'no_correct_answers': len(correct_answers[i]) }])])                    
            if not df.empty:
                df = df.groupby(['filename', 'question']).agg({ 'correct_ratio': ['count', 'sum', 'mean', 'std'], 'missing_ratio': ['mean', 'std'], 'wrong_ratio': ['mean', 'std'], 'options': 'min', 'no_correct_answers': 'min' })
                
                # Writing with xlsxwriter for vertical format on the first column and bold
                writer = pd.ExcelWriter(output_filename, engine='xlsxwriter')
                df.to_excel(writer, sheet_name='Report')
                workbook = writer.book
                worksheet = writer.sheets['Report']
                
                center_bold_format = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'bold': True})
                bold_format = workbook.add_format({'bold': True})
                
                # Applies bold format to column headings
                for row in range(df.columns.nlevels):
                    worksheet.set_row(row, None, center_bold_format)
                
                # Apply bold to the second column of the index (question)
                worksheet.set_column(1, 1, None, bold_format)
                
                vertical_format = workbook.add_format({'rotation': 90, 'align': 'center', 'valign': 'vcenter', 'bold': True})
                worksheet.set_column(0, 0, 10, vertical_format) # Set width 10 and vertical format
                
                # Restore normal orientation for the 'filename' header (at the df.columns.nlevels line)
                normal_format = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'bold': True})
                worksheet.write(df.columns.nlevels, 0, 'filename', normal_format)
                
                writer.close()
            else:
                raise Exception("Nessun dato di correzione presente.")
                
        return {"status": "success", "message": "Report generato", "file": req.outputfile, "path": str(output_filename.parent)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/review_question")
async def review_question(working_dir: str, question_file: str, question: int, export_format: str = None, output_filename: str = None):
    work_dir = os.path.join(DATA_DIR, working_dir)
    json_files = glob.glob(os.path.join(work_dir, "*.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Datafile JSON non trovato")
    data_filename = json_files[0]
        
    try:
        with TinyDB(data_filename) as db:
            students = []
            for e in db.table('exams'):
                for i, q in enumerate(e['questions']):
                    if q[0] == question_file and q[1] == question:
                        students.append((e['student_id'], i))
                        break
            
            table = []
            for student_id, i in students:
                Exam, Correction = Query(), Query()
                exam = db.table('exams').get(Exam.student_id == student_id)    
                correction = db.table('correction').get(Correction.student_id == student_id) 
                if correction is None:
                    continue
                q = exam['questions'][i]
                given = correction['given_answers'][i]
                reference_correct = set(q[2])
                marked = set(given)
                correct = reference_correct & marked
                missing = reference_correct - marked
                wrong = marked - reference_correct
                table.append({
                    "student_id": student_id,
                    "question": i + 1,
                    "file": f"{q[0]} ({q[1]})",
                    "correct_ref": list(reference_correct),
                    "marked": list(marked),
                    "correct": list(correct),
                    "missing": list(missing),
                    "wrong": list(wrong)
                })
            
            if export_format and output_filename:
                out_path = os.path.join(work_dir, output_filename)
                if export_format == 'excel':
                    df = pd.DataFrame(table)
                    # Format arrays as strings for Excel
                    for col in ["correct_ref", "marked", "correct", "missing", "wrong"]:
                        df[col] = df[col].apply(lambda x: ', '.join(x))
                    df.to_excel(out_path, index=False)
                elif export_format == 'markdown':
                    # Preparing textual data for tabulation
                    tab_data = []
                    for row in table:
                        tab_data.append([
                            row["student_id"], row["question"], row["file"], 
                            ', '.join(row["correct_ref"]), ', '.join(row["marked"]), 
                            ', '.join(row["correct"]), ', '.join(row["missing"]), 
                            ', '.join(row["wrong"])
                        ])
                    md_text = tabulate(tab_data, headers=["Student ID", "Question", "File", "Correct Ref", "Marked", "Correct", "Missing", "Wrong"], tablefmt="pipe")
                    with open(out_path, 'w', encoding='utf-8') as f:
                        f.write(md_text)
                
                return {"status": "success", "message": f"Esportato in {output_filename}", "file": output_filename, "path": work_dir, "results": table}

            return {"results": table}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/students_with_question")
async def students_with_question(working_dir: str, question_file: str, question: int, export_format: str = None, output_filename: str = None):
    work_dir = os.path.join(DATA_DIR, working_dir)
    json_files = glob.glob(os.path.join(work_dir, "*.json"))
    if not json_files:
        raise HTTPException(status_code=404, detail="Datafile JSON non trovato")
    data_filename = json_files[0]
        
    try:
        students = []
        with TinyDB(data_filename) as db:
            for e in db.table('exams'):
                for q in e['questions']:
                    if q[0] == question_file and q[1] == question:
                        students.append(e['student_id'])
                        break
        
        
        if export_format and output_filename:
            out_path = os.path.join(work_dir, output_filename)
            if export_format == 'excel':
                df = pd.DataFrame(students, columns=["Student ID"])
                df.to_excel(out_path, index=False)
            elif export_format == 'markdown':
                tab_data = [[s] for s in students]
                md_text = tabulate(tab_data, headers=["Student ID"], tablefmt="pipe")
                with open(out_path, 'w', encoding='utf-8') as f:
                    f.write(md_text)
            
            return {"status": "success", "message": f"Esportato in {output_filename}", "file": output_filename, "path": work_dir, "students": students}

        return {"students": students}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
