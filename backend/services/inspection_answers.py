import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from tinydb import Query, TinyDB


def inspection_students(database):
    with TinyDB(database, access_mode="r") as db:
        students = [
            {"student_id": str(exam["student_id"]), "fullname": exam.get("fullname") or ""}
            for exam in db.table("exams").all()
        ]
    return sorted(students, key=lambda student: student["student_id"])


def student_questions(database, student):
    with TinyDB(database, access_mode="r") as db:
        exam = db.table("exams").get(Query().student_id.test(lambda value: str(value) == student))
    if not exam:
        raise ValueError("Matricola non presente nel database dell'esame.")
    return [
        {"number": index, "choices": "ABCDEFGHIJ"[:len(question[3])]}
        for index, question in enumerate(exam["questions"], 1)
    ]


def save_answers(database, record, questions):
    answers = record["answers"]
    choices = {str(question["number"]): question["choices"] for question in questions}
    if not answers or not answers.keys() <= choices.keys():
        raise ValueError("Selezionare almeno una domanda valida e indicare la risposta o «In bianco».")
    for key in answers:
        if not set(answers[key]) <= set(choices[key]):
            raise ValueError(f"Opzioni non valide per la domanda {key}.")
        answers[key] = "".join(sorted(set(answers[key])))
    with TemporaryDirectory(prefix=".inspection-", dir=database.parent) as temp:
        staged = Path(temp) / database.name
        shutil.copy2(database, staged)
        with TinyDB(staged) as db:
            table = db.table("inspection_answers")
            row = Query()
            source = (row.batch == record["batch"]) & (row.number == record["number"]) & (row.half == record["half"])
            existing = table.get(source)
            if existing and existing["student_id"] != record["student_id"]:
                raise ValueError("Questa scansione è già stata imputata a un'altra matricola.")
            for other in table.search((row.student_id == record["student_id"]) & ~source):
                overlap = answers.keys() & other["answers"].keys()
                if overlap:
                    numbers = ", ".join(sorted(overlap, key=int))
                    raise ValueError(f"Domande già imputate da un'altra scansione: {numbers}.")
            table.upsert({**record, "revision": uuid4().hex}, source)
        staged.replace(database)


def existing_answers(database, batch, number, request):
    row = Query()
    with TinyDB(database, access_mode="r") as db:
        existing = db.table("inspection_answers").get(
            (row.batch == str(batch)) & (row.number == number) & (row.half == request.half)
        )
    if not existing:
        return {}
    if existing["student_id"] != request.student_id:
        raise ValueError("Questa scansione è già stata imputata a un'altra matricola.")
    return existing["answers"]
