"""Framework-independent school data and validation."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time
from hashlib import sha256
import re

class DataError(ValueError):
    """Incomplete or invalid data; never interpret as an empty source."""


class SourceError(DataError):
    """A failed input stage; reason contains no school content."""


@contextmanager
def source_stage(reason):
    try:
        yield
    except Exception:
        raise SourceError(reason) from None


def text(value):
    return " ".join(str(value or "").split())


def day(value, tz):
    if isinstance(value, datetime):
        return (value.astimezone(tz) if value.tzinfo else value).date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise DataError("Invalid date")
    try:
        return date.fromisoformat(value) if len(value) == 10 else day(datetime.fromisoformat(value), tz)
    except ValueError as exc:
        raise DataError("Invalid date") from exc


def instant(value, tz):
    try:
        if isinstance(value, str):
            value = date.fromisoformat(value) if len(value) == 10 else datetime.fromisoformat(value)
        if isinstance(value, date) and not isinstance(value, datetime):
            value = datetime.combine(value, time.min)
        if not isinstance(value, datetime):
            raise ValueError
        return value.astimezone(tz) if value.tzinfo else value.replace(tzinfo=tz)
    except ValueError as exc:
        raise DataError("Invalid event time") from exc


def digest(*parts):
    return sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()[:32]


@dataclass(frozen=True)
class Exam:
    key: str
    title: str
    start: datetime
    end: datetime
    details: str
    subject: str = ""
    kind: str = ""
    topics: tuple[str, ...] = ()

    @property
    def study_subject(self):
        return self.subject or self.title


@dataclass(frozen=True)
class Homework:
    title: str
    due: date | None
    minutes: int


def exam_events(rows, source, tz, provider=None):
    out = {}
    for row in rows:
        title = text(row.get("summary"))
        start, end = instant(row.get("start"), tz), instant(row.get("end"), tz)
        if not title or end <= start:
            raise DataError("Invalid calendar event")
        if cancelled(title):
            continue
        key = digest(source, title.casefold(), start.isoformat(), end.isoformat())
        description = row.get("description") or ""
        subject = kind = ""
        if provider == "schulmanager" and isinstance(description, str):
            subject = description_field(description, "Fach")
            kind = description_field(description, "Art")
            kind = re.sub(r"\s*\(#[0-9a-fA-F]{6,8}\)$", "", kind)
        out[key] = Exam(key, title, start, end, text(description)[:700], subject, kind, exam_topics(description))
    return sorted(out.values(), key=lambda e: (e.start, e.title, e.key))


def exam_topics(description):
    """Only explicitly labelled syllabus lists; never infer topics from a title."""
    if not isinstance(description,str):
        return ()
    labels = [m.group(1).strip() for line in description.splitlines()
              if (m := re.fullmatch(r"[ \t]*(?:Prüfungsstoff|Themen|Topics):[ \t]*(.+)",line,re.I))]
    if len(labels) != 1:
        return ()
    topics = tuple(dict.fromkeys(text(t) for t in labels[0].split(";") if text(t)))
    return topics if len(topics) <= 20 and all(len(t) <= 160 for t in topics) else ()


def description_field(description, label):
    values = {text(match.group(1)) for line in description.splitlines()
              if (match := re.fullmatch(rf"[ \t]*{label}:[ \t]*(.*)", line, re.I))
              and text(match.group(1))}
    return next(iter(values))[:120] if len(values) == 1 else ""


def cancelled(title):
    return bool(re.search(r"\b(entfall(?:en|t)?|entfällt|abgesagt|cancelled|canceled|ausfall)\b", title, re.I))


def response_rows(response, entity, field):
    if not isinstance(response, dict) or not isinstance(response.get(entity), dict):
        raise DataError("Missing response entity")
    rows = response[entity].get(field)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise DataError("Invalid response rows")
    return rows


def validate_todos(rows):
    ids = set()
    for row in rows:
        uid = row.get("uid")
        if not isinstance(uid, str) or not uid or uid in ids or not isinstance(row.get("summary"), str) or row.get("status") not in ("needs_action", "completed"):
            raise DataError("Invalid or ambiguous To-do response")
        if row.get("description") is not None and not isinstance(row["description"], str):
            raise DataError("Invalid To-do description")
        ids.add(uid)
    return rows
