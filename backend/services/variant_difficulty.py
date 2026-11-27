import re
from collections import Counter, defaultdict
from itertools import combinations
from string import ascii_uppercase

import numpy as np
from scipy.integrate import quad
from scipy.optimize import brentq
from scipy.special import betainc, betaincc, betaincinv
from scipy.stats import qmc
from tinydb import TinyDB

from omrexams.generate import Generate, QUESTION_RE
from services.variant_logistic import LOGISTIC_YEARS_TOP, logistic_comparisons


DEFAULT_GAP_PP = 5.0
PROBABILITY_THRESHOLD = 0.95


def academic_start_year(value: str) -> int | None:
    match = re.fullmatch(r"([1-9][0-9]{3})(?:\s*[/\-]\s*(?:[0-9]{4}|[0-9]{2})|\.0+)?", value.strip())
    return int(match[1]) if match else None


def _evidence(a, b, gap, interval, prob_a, a_beyond, b_beyond):
    return {
        "gap": gap, "interval": interval,
        "prob_a_harder": prob_a, "prob_b_harder": 1.0 - prob_a,
        "prob_a_beyond_delta": a_beyond, "prob_b_beyond_delta": b_beyond,
        "harder": a["index"] if a_beyond >= b_beyond else b["index"],
        "status": "anomaly" if max(a_beyond, b_beyond) >= PROBABILITY_THRESHOLD else "no_signal",
    }


def posterior_comparison(a, b, delta):
    a_shape = a["correct"] + 1, a["evaluated"] - a["correct"] + 1
    b_shape = b["correct"] + 1, b["evaluated"] - b["correct"] + 1

    def probability_at(gap, *, above=False):
        beta_tail = betainc if above else betaincc

        def integrand(u):
            # Integrate over quantiles of A rather than its potentially narrow density.
            threshold = min(1.0, max(0.0, betaincinv(*a_shape, u) - gap))
            return beta_tail(*b_shape, threshold)

        points = [betainc(*a_shape, x) for x in (gap, gap + 1) if 0 < x < 1]
        result, _ = quad(integrand, 0.0, 1.0, epsabs=1e-8, points=points)
        return min(1.0, max(0.0, result))

    prob_a = probability_at(0.0)
    a_beyond = probability_at(-delta)
    b_beyond = probability_at(delta, above=True)
    interval = [brentq(lambda gap: probability_at(gap) - q, -1.0, 1.0, xtol=1e-7)
                for q in (0.025, 0.975)]
    return _evidence(a, b, a_shape[0] / sum(a_shape) - b_shape[0] / sum(b_shape),
                     interval, prob_a, a_beyond, b_beyond)


def adjusted_comparison(a, b, counts_a, counts_b, delta):
    shared = sorted(counts_a.keys() & counts_b.keys())
    if not shared:
        return {"status": "no_shared_courses"}
    total = sum(counts_a[course]["n"] + counts_b[course]["n"] for course in shared)
    draws = qmc.Sobol(d=2 * len(shared), scramble=True, seed=917).random_base2(15)
    distribution = np.zeros(len(draws))
    mean = 0.0
    courses = []
    for i, course in enumerate(shared):
        x, y = counts_a[course], counts_b[course]
        weight = (x["n"] + y["n"]) / total
        x_correct, y_correct = x["correct"] + 1, y["correct"] + 1
        distribution += weight * (
            betaincinv(x_correct, x["n"] + 2 - x_correct, draws[:, 2 * i])
            - betaincinv(y_correct, y["n"] + 2 - y_correct, draws[:, 2 * i + 1])
        )
        mean += weight * (x_correct / (x["n"] + 2) - y_correct / (y["n"] + 2))
        courses.append({"course": course, "weight": weight, "a": dict(x), "b": dict(y)})
    evidence = _evidence(
        a, b, mean, np.quantile(distribution, [0.025, 0.975]).tolist(), float(np.mean(distribution < 0)),
        float(np.mean(distribution < -delta)), float(np.mean(distribution > delta)),
    )
    return {**evidence, "courses": courses,
            "excluded_a": a["evaluated"] - sum(row["a"]["n"] for row in courses),
            "excluded_b": b["evaluated"] - sum(row["b"]["n"] for row in courses)}


def option_layout(question):
    order = question[3] if len(question) > 3 else None
    if (not isinstance(order, list) or not 1 <= len(order) <= len(ascii_uppercase)
            or any(type(index) is not int for index in order)
            or sorted(order) != list(range(len(order)))):
        return None
    # The generator stores printed position -> source position.
    mapping = {letter: ascii_uppercase[index] for letter, index in zip(ascii_uppercase, order)}
    if not set(question[2]) <= mapping.keys():
        return None
    return mapping, frozenset(mapping[letter] for letter in question[2])


def option_diagnostics(layouts, counts, evaluated):
    if len(layouts) != 1:
        return {"status": "inconsistent" if layouts else "unavailable"}
    size, expected = next(iter(layouts))
    return {
        "status": "ok",
        "correct_options": len(expected),
        "counted": evaluated,
        "options": [
            {"label": option, "expected": option in expected, "marked": counts[option]}
            for option in ascii_uppercase[:size]
        ],
    }


def variant_difficulty(database, questions_dir, delta_pp=DEFAULT_GAP_PP, student_groups=None, dimensions=(),
                       *, reference_year: int | None = None, logistic: bool = False):
    if "cohort" in dimensions and reference_year is None:
        raise ValueError("L’anno accademico di riferimento è obbligatorio per l’analisi per coorte.")
    with TinyDB(database) as db:
        exams = db.table("exams").all()
        corrections = {str(row["student_id"]): row for row in db.table("correction").all()}
    counts = defaultdict(Counter)
    course_counts = defaultdict(lambda: defaultdict(Counter))
    logistic_counts = defaultdict(lambda: defaultdict(Counter))
    evaluated_students = defaultdict(set)
    option_layouts = defaultdict(set)
    option_counts = defaultdict(Counter)
    adjusted = "course" in dimensions
    coverage = {dimension: set() for dimension in dimensions}
    invalid_cohorts = set()
    breakdowns = [()] + [(dimension,) for dimension in dimensions]
    if len(dimensions) == 2:
        breakdowns.append(dimensions)
    performance = {fields: defaultdict(Counter) for fields in breakdowns}
    for exam in exams:
        student = str(exam["student_id"])
        labels = {field: value for field, value in (student_groups or {}).get(student, {}).items() if value}
        if reference_year is not None and "cohort" in dimensions and "cohort" in labels:
            start = academic_start_year(labels["cohort"])
            if start is None or start > reference_year:
                invalid_cohorts.add(student)
                del labels["cohort"]
            else:
                labels["cohort"] = reference_year - start
        for dimension in dimensions:
            if dimension in labels:
                coverage[dimension].add(student)
        cohorts = [performance[fields][tuple(labels.get(field) for field in fields)] for fields in breakdowns]
        for stats in cohorts:
            stats["students"] += 1
        has_evaluated = False
        correction = corrections.get(student, {})
        unread = set(correction.get("unread_questions", []))
        doubtful = correction.get("doubtful", [])
        answers = correction.get("given_answers", [])
        for i, question in enumerate(exam["questions"]):
            key = (question[0], question[1])
            tally = counts[key]
            tally["assigned"] += 1
            layout = option_layout(question)
            if layout is not None:
                option_layouts[key].add((len(layout[0]), layout[1]))
            for stats in cohorts:
                stats["assigned"] += 1
            if i + 1 in unread or i >= len(answers) or i < len(doubtful) and doubtful[i]:
                continue
            marked = set(answers[i])
            if layout is not None and marked <= layout[0].keys():
                mapping, _ = layout
                tally["option_evaluated"] += 1
                option_counts[key].update(mapping[letter] for letter in marked)
            evaluated_students[key].add(student)
            tally["evaluated"] += 1
            correct = marked == set(question[2])
            tally["correct"] += correct
            tally["blank"] += not marked
            has_evaluated = True
            for stats in cohorts:
                stats["evaluated"] += 1
                stats["correct"] += correct
                stats["blank"] += not marked
            course = labels.get("course")
            if course:
                course_counts[key][course]["n"] += 1
                course_counts[key][course]["correct"] += correct
                if logistic and "cohort" in labels:
                    stratum = course, min(labels["cohort"], LOGISTIC_YEARS_TOP)
                    logistic_counts[key][stratum]["n"] += 1
                    logistic_counts[key][stratum]["correct"] += correct
        if has_evaluated:
            for stats in cohorts:
                stats["students_evaluated"] += 1

    sources = defaultdict(list)
    root = questions_dir.resolve()
    for path in root.rglob("*.md"):
        if path.is_file() and path.resolve().is_relative_to(root):
            sources[path.name].append(path)
    groups, warnings = [], []
    if invalid_cohorts:
        warnings.append(f"Anni dall’iscrizione non calcolabili per {len(invalid_cohorts)} studenti: "
                        "anno non valido o successivo all’anno di riferimento.")
    for filename in sorted({filename for filename, _ in counts}):
        matching = sources[filename]
        if len(matching) != 1:
            reason = "sorgente mancante" if not matching else "più sorgenti con lo stesso nome"
            warnings.append(f"{filename}: {reason}. File escluso dal confronto.")
            continue
        try:
            source_groups = Generate.question_variant_groups(matching[0])
        except (OSError, ValueError) as exc:
            warnings.append(f"{filename}: sorgente non leggibile ({exc}).")
            continue
        available = {index for group in source_groups for _, index in group}
        if any(source == filename and index not in available for source, index in counts):
            warnings.append(f"{filename}: alcuni indici d’esame non esistono nella sorgente attuale.")
        for group in source_groups:
            if len(group) < 2 or not any((filename, index) in counts for _, index in group):
                continue
            group_name = QUESTION_RE.search(group[0][0]).group(1).strip()
            variants = []
            for text, index in sorted(group, key=lambda item: item[1]):
                key = (filename, index)
                tally = counts[key]
                evaluated = tally["evaluated"]
                variants.append({
                    "index": index,
                    "title": QUESTION_RE.search(text).group(1).strip(),
                    "assigned": tally["assigned"], "evaluated": evaluated,
                    "excluded": tally["assigned"] - evaluated,
                    "correct": tally["correct"], "blank": tally["blank"],
                    "option_diagnostics": option_diagnostics(option_layouts[key], option_counts[key],
                                                             tally["option_evaluated"]),
                })
            comparisons = []
            for a, b in combinations(variants, 2):
                pair = {"a": a["index"], "b": b["index"], "gap": None, "status": "insufficient"}
                comparisons.append(pair)
                students_a = evaluated_students[(filename, a["index"])]
                students_b = evaluated_students[(filename, b["index"])]
                if students_a & students_b:
                    pair["status"] = "overlap"
                elif students_a and students_b:
                    pooled = posterior_comparison(a, b, delta_pp / 100)
                    if not adjusted:
                        pair.update(pooled)
                    else:
                        pair["pooled"] = pooled
                        pair.update(adjusted_comparison(a, b, course_counts[(filename, a["index"])],
                                                        course_counts[(filename, b["index"])], delta_pp / 100))
            if logistic:
                # The per-group likelihood assumes at most one answer from each student.
                seen = set()
                overlapping = False
                for variant in variants:
                    students = evaluated_students[filename, variant["index"]]
                    overlapping |= bool(seen & students) or len(students) != variant["evaluated"]
                    seen.update(students)
                by_variant = {v["index"]: logistic_counts[filename, v["index"]] for v in variants}
                extra = {} if overlapping else logistic_comparisons(by_variant, comparisons, delta_pp / 100)
                for pair in comparisons:
                    a, b = pair["a"], pair["b"]
                    fit = extra[a, b] if not overlapping else {"status": "overlap"}
                    if fit["status"] == "estimated":
                        fit = {**fit, **_evidence(
                            {"index": a}, {"index": b}, fit["gap"], fit["interval"], fit["prob_a_harder"],
                            fit["prob_a_beyond_delta"], fit["prob_b_beyond_delta"],
                        )}
                    pair["logistic"] = fit
            groups.append({"file": filename, "title": group_name, "variants": variants, "comparisons": comparisons})

    groups.sort(key=lambda group: not any(pair["status"] == "anomaly" for pair in group["comparisons"]))
    unique_students = {str(exam["student_id"]) for exam in exams}
    return {
        "groups": groups, "warnings": warnings, "delta_pp": delta_pp,
        "probability_threshold": PROBABILITY_THRESHOLD, "adjusted": adjusted,
        "reference_year": reference_year if "cohort" in dimensions else None,
        "logistic_enabled": logistic,
        "students_with_course": len(coverage["course"]) if adjusted else None,
        "student_count": len(unique_students),
        "coverage": {field: len(students) for field, students in coverage.items()},
        "performance": [
            {"dimensions": fields, "rows": [
                {"labels": labels, **{key: stats[key] for key in
                 ("students", "students_evaluated", "assigned", "evaluated", "correct", "blank")}}
                for labels, stats in sorted(buckets.items(), key=lambda entry: tuple(
                    (label is None, label if label is not None else "") for label in entry[0]))
            ]}
            for fields, buckets in performance.items()
        ],
    }
