"""Read school homework, honoring matching personal-list completion states."""
from datetime import datetime, timedelta
import re
from ..models import DataError, Homework, day, text
from ..planning.budget import estimate


def marker_states(items):
    result = {}
    for item in items:
        for line in (item.get("description") or "").splitlines():
            if line.startswith(("[Untis:", "Untis-ID: ", "[Schulmanager:")):
                # Prefer completed when duplicates exist.
                result[line] = "completed" if item["status"] == "completed" or result.get(line) == "completed" else "needs_action"
    return result


def schulmanager_list_date(title):
    """A date in the source title is a listing date, not a proven due date."""
    match = re.match(r"^\[([^\]]+)\]", title)
    if match:
        for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
            try:
                return datetime.strptime(match.group(1), fmt).date()
            except ValueError:
                pass
    return None


def select_homework(provider, source, personal, today, tz, include_backlog=False, evening=False):
    states = marker_states(personal)
    personal_due = {}
    for item in personal:
        if not item.get("due"):
            continue
        for line in (item.get("description") or "").splitlines():
            if line in states:
                try:
                    value = day(item["due"], tz)
                except DataError:
                    continue
                personal_due.setdefault(line, set()).add(value)
    results = []
    seen = set()
    for row in source:
        if not isinstance(row, dict):
            raise DataError("Invalid homework record")
        listed = None
        if provider == "untis":
            uid = row.get("homework_id")
            if uid is None or not isinstance(row.get("completed"), bool):
                raise DataError("Invalid Untis homework")
            markers = (f"[Untis:{uid}]", f"Untis-ID: {uid}")
            title = text(row.get("subject")) + ": " + text(row.get("text"))
            done = row["completed"]
            due = day(row["due_date"], tz) if row.get("due_date") else None
        else:
            uid = row["uid"]
            markers = (f"[Schulmanager:{uid}]",)
            title = text(row["summary"])
            listed = schulmanager_list_date(title)
            done = row["status"] == "completed"
            due = day(row["due"], tz) if row.get("due") else None
        if uid in seen:
            continue
        seen.add(uid)
        status = [states[m] for m in markers if m in states]
        if due is None:
            dates = set().union(*(personal_due.get(m, set()) for m in markers))
            if len(dates) == 1:
                due = dates.pop()
        if done or "completed" in status or not title.strip(": "):
            continue
        if due is not None and due > today + timedelta(days=0 if evening else 1):
            continue
        reference = due or listed
        if listed and listed > today and due is None:
            continue
        if not include_backlog and not status and (reference is None or reference < today-timedelta(days=7)):
            continue
        results.append(Homework(title[:220],due,estimate(title)))
    return results
