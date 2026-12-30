"""Pure grade validation, school periods and weighted summaries."""
from datetime import date
from math import isfinite
import re
from uuid import uuid4
from .scales import assessment, same_input

KINDS = {"exam": 2.0, "test": 1.0, "oral": 1.0, "presentation": 1.0,
         "practical": 1.0, "other": 1.0}
ALIASES = {
    "mathematik": ("mathe", "m", "ma"), "deutsch": ("d", "de"),
    "englisch": ("e", "en", "english"), "französisch": ("f", "fr", "franz"),
    "geschichte": ("ge", "g"), "biologie": ("bio", "b"),
    "physik": ("ph",), "chemie": ("ch",),
    "geografie": ("geo", "erdkunde", "geographie"), "latein": ("l", "lat"),
}


def subject_key(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80:
        raise ValueError("Invalid subject")
    key = " ".join(value.casefold().split())
    return next((name for name, aliases in ALIASES.items() if key in aliases), key)


def numeric(value, low, high):
    if isinstance(value, bool):
        raise ValueError("Invalid number")
    number = float(str(value).replace(",", "."))
    if not isfinite(number) or not low <= number <= high:
        raise ValueError("Number out of range")
    return number


def period(when):
    year = when.year if when.month >= 9 else when.year - 1
    half = 1 if when.month >= 9 or when.month == 1 else 2
    return f"{year}/{year + 1}", half


def new_book():
    return {"grades": {}, "targets": {}, "weights": {}}


def put_grade(book, data, today, grade_id=None, *, evaluated=None):
    subject = subject_key(data["subject"])
    when = date.fromisoformat(data["date"])
    if when > today or when.year < 1900:
        raise ValueError("Invalid grade date")
    kind = data["kind"]
    if kind not in KINDS:
        raise ValueError("Invalid grade type")
    if grade_id is not None and grade_id not in book["grades"]:
        raise ValueError("Unknown grade")
    key = grade_id or uuid4().hex
    note = data.get("note", "")
    exam = data.get("exam", "")
    if not isinstance(note, str) or len(note) > 500 or not isinstance(exam, str) or len(exam) > 240:
        raise ValueError("Invalid grade details")
    weight = data.get("weight")
    old=book["grades"].get(key,{})
    scale=data.get("scale","grade")
    existing=old.get("assessment")
    if old.get("subject")==subject and same_input(existing,data["grade"],scale):
        evaluated=existing
    evaluated=evaluated or assessment(data["grade"],scale)
    book["grades"][key] = {"subject": subject, "date": when.isoformat(),
                            "kind": kind, "grade": evaluated["grade"], "assessment":evaluated,
                            "weight": None if weight is None else numeric(weight, 0.1, 100),
                            "note": note, "exam": exam}
    return key


def weight_for(book, row):
    if row["weight"] is not None:
        return row["weight"]
    return book["weights"].get(row["subject"], {}).get(row["kind"], KINDS[row["kind"]])


def average(book, rows):
    total = sum(weight_for(book, row) for row in rows)
    return sum(row["grade"] * weight_for(book, row) for row in rows) / total if total else None


def summary(book, today, year=None, half=None, *, rounded=True):
    year = year or period(today)[0]
    groups = {}
    for row in book["grades"].values():
        when = date.fromisoformat(row["date"])
        school_year, semester = period(when)
        if when > today or school_year != year or (half is not None and half != semester):
            continue
        groups.setdefault(row["subject"], []).append(row)
    subjects = {}
    means = []
    for subject in sorted(groups.keys() | book["targets"].keys()):
        rows = groups.get(subject, [])
        mean = average(book, rows)
        if mean is not None:
            means.append(mean)
        months = sorted({row["date"][:7] for row in rows})
        trend = {month: round(average(book, [r for r in rows if r["date"][:7] <= month]), 2) for month in months}
        subjects[subject] = {"average": (round(mean, 2) if rounded else mean) if mean is not None else None,
                             "target": book["targets"].get(subject), "count": len(rows),
                             "trend": trend}
    return {"school_year": year, "half": half, "subjects": subjects,
            "average": round(sum(means) / len(means), 2) if means else None}


def match_subject(title, subjects):
    """Only use an unambiguous whole subject/alias, never arbitrary substrings."""
    found = []
    for subject in subjects:
        names = (subject, *ALIASES.get(subject, ()))
        if any(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", title.casefold()) for name in names):
            found.append(subject)
    return found[0] if len(found) == 1 else None


def prioritize(candidates, book, today):
    subjects = summary(book, today, rounded=False)["subjects"]
    def key(candidate):
        exam, _ = candidate
        days = (exam.start.date() - today).days
        subject = match_subject(exam.study_subject, subjects)
        info = subjects.get(subject, {})
        mean, target = info.get("average"), info.get("target")
        need = max(0, mean - (target if target is not None else 3.0)) if mean is not None else 0
        # Never move an exam tomorrow behind a later exam; favor need only
        # within the same urgency band, and retain deterministic tie-breaking.
        urgency = 0 if days == 1 else 1 if days <= 3 else 2 if days <= 7 else 3 if days <= 14 else 4
        return urgency, -need, days, exam.start, exam.key
    return sorted(candidates, key=key)
