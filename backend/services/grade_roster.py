import math
import os
from tempfile import NamedTemporaryFile

import xlrd
from openpyxl import load_workbook


ID_HEADERS = {"matricola", "id", "student_id", "student id", "numero di matricola"}


def _header(value):
    return value.strip().casefold() if isinstance(value, str) else ""


def _identity(cell):
    if cell.data_type in ("f", "e"):
        raise ValueError(f"Matricola non leggibile nella cella {cell.coordinate}.")
    return _identity_value(cell.value, cell.coordinate if cell.value is not None else "")


def _identity_value(value, coordinate):
    if isinstance(value, str):
        return value.strip()
    if type(value) is int:
        return str(value)
    if type(value) is float and value.is_integer():
        return str(int(value))
    if value is None:
        return ""
    raise ValueError(f"Matricola non valida nella cella {coordinate}.")


def _read_grades(workbook):
    if "Voti" not in workbook.sheetnames:
        raise ValueError("Il file selezionato non contiene il foglio Voti.")
    sheet = workbook["Voti"]
    mark_columns = [cell.column for cell in sheet[3] if cell.value == "tentative_mark"]
    if sheet["A4"].value != "student_id" or len(mark_columns) != 1:
        raise ValueError("Intestazioni del file voti OMRExams non riconosciute.")
    marks = {}
    for row in sheet.iter_rows(min_row=5, max_col=mark_columns[0]):
        identity = _identity(row[0])
        if not identity:
            continue
        if identity in marks:
            raise ValueError(f"Matricola duplicata nel file voti: {identity}.")
        value = row[-1].value
        if row[-1].data_type in ("e", "f") or (value not in (None, "ASS")
                and (type(value) not in (float, int) or not math.isfinite(value))):
            raise ValueError(f"Voto non valido nel file voti per la matricola {identity}.")
        marks[identity] = value * 30 if type(value) in (float, int) else None
    return marks


def _find_roster_header(workbook, sheet_name, id_header):
    if sheet_name and sheet_name not in workbook.sheetnames:
        raise ValueError("Il nome del foglio studenti non corrisponde a nessun foglio.")
    sheets = [workbook[sheet_name]] if sheet_name else workbook.worksheets
    names = {_header(id_header)} if id_header else ID_HEADERS
    candidates = []
    for sheet in sheets:
        for row in sheet.iter_rows(max_row=min(sheet.max_row, 100)):
            candidates.extend((sheet, cell.row, cell.column) for cell in row if _header(cell.value) in names)
    return _unique_roster_header(candidates)


def _unique_roster_header(candidates):
    if not candidates:
        raise ValueError("Colonna matricola non trovata nelle prime 100 righe: indica l’intestazione esatta.")
    if len(candidates) != 1:
        raise ValueError("Più colonne possono contenere le matricole: specifica il foglio e l’intestazione esatta.")
    return candidates[0]


def _same_value(actual, expected):
    return type(actual) in (int, float) and math.isclose(actual, expected, rel_tol=1e-14, abs_tol=1e-13)


def _group_columns(headers, sheet_name, id_column, course_header, cohort_header):
    columns = {}
    for field, name in (("course", course_header), ("cohort", cohort_header)):
        if not name:
            continue
        matches = [i for i, value in enumerate(headers, 1) if _header(value) == _header(name)]
        if len(matches) != 1 or matches[0] in (id_column, *columns.values()):
            raise ValueError(f"Indica un’intestazione distinta e univoca nel foglio {sheet_name}: «{name}».")
        columns[field] = matches[0]
    return columns


def _collect_student_groups(rows):
    groups = {}
    for student, labels in rows:
        if not student:
            continue
        if student in groups:
            raise ValueError(f"Matricola duplicata nell’elenco studenti: {student}.")
        groups[student] = labels
    return groups


def _read_xls_groups(path, course_header, cohort_header, sheet_name, id_header):
    workbook = xlrd.open_workbook(path, on_demand=True)
    try:
        if sheet_name and sheet_name not in workbook.sheet_names():
            raise ValueError("Il nome del foglio studenti non corrisponde a nessun foglio.")
        sheets = [workbook.sheet_by_name(sheet_name)] if sheet_name else workbook.sheets()
        names = {_header(id_header)} if id_header else ID_HEADERS
        sheet, header, id_column = _unique_roster_header([
            (sheet, row, column)
            for sheet in sheets
            for row in range(min(sheet.nrows, 100))
            for column, value in enumerate(sheet.row_values(row), 1)
            if _header(value) in names
        ])
        columns = _group_columns(sheet.row_values(header), sheet.name, id_column, course_header, cohort_header)

        def records():
            for index in range(header + 1, sheet.nrows):
                row = sheet.row(index)
                cell = row[id_column - 1]
                coordinate = f"R{index + 1}C{id_column}"
                if cell.ctype == xlrd.XL_CELL_ERROR:
                    raise ValueError(f"Matricola non leggibile nella cella {coordinate}.")
                if cell.ctype in (xlrd.XL_CELL_BOOLEAN, xlrd.XL_CELL_DATE):
                    raise ValueError(f"Matricola non valida nella cella {coordinate}.")
                yield _identity_value(cell.value, coordinate), {
                    field: str(label.value).strip() if label.ctype != xlrd.XL_CELL_ERROR else ""
                    for field, column in columns.items() for label in (row[column - 1],)
                }

        return _collect_student_groups(records())
    finally:
        workbook.release_resources()


def read_student_groups(path, course_header, cohort_header="", sheet_name="", id_header=""):
    if path.suffix.lower() == ".xls":
        return _read_xls_groups(path, course_header, cohort_header, sheet_name, id_header)
    workbook = load_workbook(path, read_only=True)
    try:
        sheet, header_row, id_column = _find_roster_header(workbook, sheet_name, id_header)
        columns = _group_columns([cell.value for cell in sheet[header_row]], sheet.title,
                                 id_column, course_header, cohort_header)
        return _collect_student_groups(
            (_identity(row[id_column - 1]), {
                field: str(cell.value).strip() if cell.value is not None and cell.data_type not in ("f", "e") else ""
                for field, column in columns.items() for cell in (row[column - 1],)
            })
            for row in sheet.iter_rows(min_row=header_row + 1, max_col=max((id_column, *columns.values())))
        )
    finally:
        workbook.close()


def fill_grade_roster(grades_path, roster_path, destination, id_header="", sheet_name="", grade_header="Voto /30"):
    grades = load_workbook(grades_path, read_only=True)
    try:
        marks = _read_grades(grades)
    finally:
        grades.close()

    roster = load_workbook(roster_path)
    try:
        sheet, header_row, id_column = _find_roster_header(roster, sheet_name, id_header)
        roster_rows = {}
        for row in range(header_row + 1, sheet.max_row + 1):
            identity = _identity(sheet.cell(row, id_column))
            if not identity:
                continue
            if identity in roster_rows:
                raise ValueError(f"Matricola duplicata nell’elenco studenti: {identity}.")
            roster_rows[identity] = row

        grade_columns = [cell.column for cell in sheet[header_row] if _header(cell.value) == _header(grade_header)]
        if len(grade_columns) > 1 or id_column in grade_columns:
            raise ValueError("La colonna di destinazione del voto è ambigua o coincide con la matricola.")
        grade_column = grade_columns[0] if grade_columns else sheet.max_column + 1
        expected = {}
        out_of_range, non_numeric = [], []
        for identity in roster_rows.keys() & marks.keys():
            score = marks[identity]
            if score is None:
                non_numeric.append(identity)
            elif not 0 <= score <= 30:
                out_of_range.append(identity)
            else:
                expected[identity] = score
        if not expected:
            raise ValueError("Nessuna matricola ha un voto esportabile in trentesimi; non è stata creata alcuna copia.")

        header_cell = sheet.cell(header_row, grade_column)
        header_cell.value = grade_header
        header_cell.data_type = "s"
        for identity, score in expected.items():
            cell = sheet.cell(roster_rows[identity], grade_column)
            if cell.value is not None and not _same_value(cell.value, score):
                raise ValueError(f"La colonna di destinazione contiene un valore diverso per {identity}. Scegli un’altra colonna.")
            cell.value = score
            if cell.number_format == "General":
                cell.number_format = "0.00"

        with NamedTemporaryFile(suffix=".xlsx", dir=destination.parent) as temp:
            roster.save(temp.name)
            check = load_workbook(temp.name, read_only=True)
            try:
                checked_sheet = check[sheet.title]
                by_row = {roster_rows[identity]: identity for identity in expected}
                verified = 0
                for row_index, cells in enumerate(checked_sheet.iter_rows(
                    min_row=min(by_row), max_row=max(by_row), max_col=max(id_column, grade_column),
                ), min(by_row)):
                    if row_index not in by_row:
                        continue
                    identity = by_row[row_index]
                    if _identity(cells[id_column - 1]) != identity or not _same_value(cells[grade_column - 1].value, expected[identity]):
                        raise ValueError(f"Verifica del file salvato fallita per la matricola {identity}.")
                    verified += 1
                if verified != len(expected):
                    raise ValueError("Verifica del file salvato fallita: mancano righe attese.")
            finally:
                check.close()
            os.link(temp.name, destination)
    finally:
        roster.close()

    return {
        "written": len(expected),
        "missing_from_grades": sorted(roster_rows.keys() - marks.keys()),
        "missing_from_roster": sorted(marks.keys() - roster_rows.keys()),
        "non_numeric": sorted(non_numeric),
        "out_of_range": sorted(out_of_range),
    }
