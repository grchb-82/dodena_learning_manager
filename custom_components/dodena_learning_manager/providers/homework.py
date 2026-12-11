"""Read school homework, honoring matching personal-list completion states."""
from datetime import timedelta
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


def select_homework(provider, source, personal, today, tz, include_backlog=False):
    states = marker_states(personal)
    results = []
    seen = set()
    for row in source:
        if not isinstance(row, dict):
            raise DataError("Invalid homework record")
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
            done = row["status"] == "completed"
            due = day(row["due"], tz) if row.get("due") else None
        if uid in seen:
            continue
        seen.add(uid)
        status = [states[m] for m in markers if m in states]
        if done or "completed" in status or not title.strip(": "):
            continue
        if due is not None and due > today + timedelta(days=1):
            continue
        if not include_backlog and not status and (due is None or due < today-timedelta(days=7)):
            continue
        results.append(Homework(title[:220],due,estimate(title)))
    return results
