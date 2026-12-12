"""Small, time-limited feedback history and adaptation helpers."""
from datetime import timedelta


def recipient(profile):
    return profile.get("notify") or ""


def data_for(state):
    return state.setdefault("feedback", {"pending": {}, "history": [], "sent": []})


def prune(data, now):
    cutoff = (now.date() - timedelta(days=89)).isoformat()
    data["history"] = [r for r in data["history"] if r["day"] >= cutoff]
    data["sent"] = [r for r in data["sent"] if r["day"] >= cutoff]
    data["pending"] = {key: r for key, r in data["pending"].items()
                       if r["expires"] > now.timestamp()}


def latest_for(profile, state, exam_key, scope, today):
    if not profile.get("feedback_enabled") or not profile.get("feedback_adaptive", True):
        return None
    # A reopened or removed task is not evidence that the lesson was mastered.
    rows = [r for r in state.get("feedback", {}).get("history", [])
            if r["kind"] == "session" and r.get("exam") == exam_key
            and r.get("scope") == scope and not r.get("goal")
            and (today-timedelta(days=7)).isoformat() <= r["day"] <= today.isoformat()
            and state["records"].get(r.get("task"), {}).get("completed_on") == r.get("completed_on")
            and state["records"].get(r.get("task"), {}).get("completion_revision") == r.get("completion_revision")]
    return max(rows, key=lambda r: r["at"], default=None)


def workload_factor(profile, state, today):
    if not profile.get("load_feedback") or not profile.get("feedback_adaptive", True):
        return 1.0
    rows = [r for r in state.get("feedback", {}).get("history", []) if r["kind"] == "load"
            and r["day"] >= (today-timedelta(days=13)).isoformat() and r["day"] <= today.isoformat()]
    rows = sorted(rows, key=lambda r: r["at"])[-3:]
    if rows and rows[-1]["day"] == today.isoformat() and rows[-1]["answer"] == "over":
        return 0.75
    if sum(r["answer"] == "over" for r in rows) >= 2:
        return 0.8
    # "Too little" is not a request for arbitrary extra assignments. Only
    # actual exam-related needs can use the normal time allowance again.
    return 1.0


def can_ask_load(profile, data, today):
    days = int(profile.get("feedback_frequency", "3"))
    start = today - timedelta(days=today.weekday())
    asked = [r for r in data["sent"] if r["kind"] == "load" and r["day"] >= start.isoformat()]
    return not any(r["day"] == today.isoformat() for r in asked) and len(asked) < {1: 7, 3: 3, 7: 1}[days]
