"""Framework-independent school data and validation."""
from dataclasses import dataclass
from datetime import date, datetime, time
from hashlib import sha256
import re

class DataError(ValueError):
    """Incomplete or invalid data; never interpret as an empty source."""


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


@dataclass(frozen=True)
class Homework:
    title: str
    due: date | None
    minutes: int


def exam_events(rows, source, tz):
    out = {}
    for row in rows:
        title = text(row.get("summary"))
        start, end = instant(row.get("start"), tz), instant(row.get("end"), tz)
        if not title or end <= start:
            raise DataError("Invalid calendar event")
        if cancelled(title):
            continue
        key = digest(source, title.casefold(), start.isoformat(), end.isoformat())
        out[key] = Exam(key, title, start, end, text(row.get("description"))[:700])
    return sorted(out.values(), key=lambda e: (e.start, e.title, e.key))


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
