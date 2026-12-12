"""Per-exam evidence and study decisions; time estimates are not mastery scores."""
from dataclasses import dataclass
from datetime import date, timedelta
import re

from ..models import digest
from .phases import phase

SPACING = {1: 4, 2: 3, 3: 2, 4: 1, 5: 1}
MINUTES = {1: 5, 2: 10, 3: 15, 4: 20, 5: 10}


def context_for(exam, level="auto"):
    """Keep the exact exam and content identity, not a subject-wide history."""
    label = f"{exam.kind} {exam.title}"
    if re.search(r"\b(klassenarbeit|schulaufgabe|klausur|arbeit|prüfung|exam)\b", label, re.I):
        assessment = "major"
    elif re.search(r"\b(test|kurztest|vokabeltest|quiz)\b", label, re.I):
        assessment = "short"
    else:
        assessment = "unknown"
    return {"exam_key": exam.key, "scope": digest(exam.study_subject, exam.details),
            "subject": exam.study_subject[:80], "exam_date": exam.start.date().isoformat(),
            "assessment": assessment, "level": level, "source_topics": list(exam.topics), "title": exam.title[:240]}


def completion_date(record):
    try:
        return date.fromisoformat(record.get("completed_on") or "")
    except (ValueError, TypeError):
        return None


def evidence(context, records, today):
    """Legacy records without scope count for the same exam identity only.

    Changed exam content does not inherit mastery or phase coverage. A same-day
    completion still consumes today's effort, even after a content change.
    """
    exam_day = date.fromisoformat(context["exam_date"])
    completed = [(r, d) for r in records
                 if r.get("exam", context["exam_key"]) == context["exam_key"]
                 and not r.get("dismissed")
                 and (d := completion_date(r)) is not None and d <= today and d < exam_day]
    matching = [(r, d) for r, d in completed
                if not r.get("scope") or r["scope"] == context["scope"]]
    return {"completed_minutes": sum(max(0, r.get("minutes", 0)) for r, _ in matching),
            "completed_sessions": len(matching),
            "completed_days": len({d for _, d in matching}),
            "completed_phases": sorted({r["phase"] for r, _ in matching if r.get("phase") in MINUTES}),
            "last_completed": max((d.isoformat() for _, d in matching), default=None),
            "completed_today": any(d == today for _, d in completed)}


def limited_preparation(context, progress, days, band):
    """One modest earlier check for thin evidence near an exam, not a quota.

    A short test with one substantive practice may use normal spacing. For an
    ordinary/unknown assessment, one day of preparation is thin evidence.
    Very brief sessions or only orientation also merit a check near the exam.
    Educational level changes methods, not the number of mandatory minutes.
    """
    phases = progress["completed_phases"]
    substantive = any(p >= 2 for p in phases)
    practice = any(p >= 3 for p in phases)
    reference = 5 if band == "6-9" else 10
    return (progress["completed_days"] < (1 if context["assessment"] == "short" else 2)
            or not substantive or progress["completed_minutes"] < reference
            or (days <= 5 and not practice))


@dataclass(frozen=True)
class SessionDecision:
    minutes: int
    reason: str
    knowledge: str
    preparation: str


def decide(context, today, records, feedback, band, session_cap):
    days = (date.fromisoformat(context["exam_date"]) - today).days
    p = phase(days)
    progress = evidence(context, records, today)
    last = progress["last_completed"]
    since = (today - date.fromisoformat(last)).days if last else 999
    knowledge = "unknown"
    if feedback:
        age = (today - date.fromisoformat(feedback["day"])).days
        if 0 <= age <= 7:
            knowledge = feedback["answer"]
    thin = limited_preparation(context, progress, days, band)
    status = ("secure_feedback" if knowledge == "secure" else "help_needed" if knowledge == "help"
              else "practice_needed" if knowledge == "practice" else
              "limited_preparation" if thin else "preparation_recorded")
    if p is None:
        return SessionDecision(0, "no_upcoming_exams", knowledge, status)
    if progress["completed_today"]:
        return SessionDecision(0, "daily_need_met", knowledge, status)
    spacing, base = SPACING[p], MINUTES[p]
    if band == "6-9":
        base = min(base, 10)
    elif band == "16-18" and p in (2, 3, 4):
        base += 5
    reason = "scheduled_review"
    if knowledge == "secure":
        # Never use a lack of historical minutes to override positive feedback.
        if age < (2 if days == 1 else max(5 if feedback.get("evidence_type") == "external_check" else 4 if feedback.get("evidence_type") == "self_check" else 3, spacing)):
            return SessionDecision(0, "mastery_feedback", knowledge, status)
        base = 5 if days == 1 else min(base, 10)
    elif knowledge in ("practice", "help"):
        spacing = min(spacing, 1 if days <= 7 else 2)
        if knowledge == "help":
            base = min(base, 10)
    elif 4 <= days <= 5 and last and thin and since == 1:
        # Thin preparation may justify one short check a day earlier. Once
        # evidence grows, normal spacing resumes. No retroactive phase backlog.
        spacing = 1
        base = min(base, 10 if band == "6-9" else 15)
        reason = "limited_preparation"
    if since < spacing:
        return SessionDecision(0, "review_interval", knowledge, status)
    return SessionDecision(min(base, session_cap), reason, knowledge, status)


def next_review(context, today, records, feedback, band, cap, rest_day, earliest):
    """Pedagogical estimate only; future school/homework loads are unknown."""
    exam_day = date.fromisoformat(context["exam_date"])
    candidate = max(today, earliest)
    records = [r for r in records if (d := completion_date(r)) is not None and d <= today]
    while candidate < exam_day:
        explicit_rest = ((rest_day == "saturday" and candidate.weekday() == 5)
                         or (rest_day == "sunday" and candidate.weekday() == 6))
        if not explicit_rest and decide(context, candidate, records, feedback, band, cap).minutes:
            return candidate.isoformat()
        candidate += timedelta(days=1)
    return None


def report(context, today, records, feedback, band, cap, rest_day, decision, reason, allocated=0):
    """Return a JSON-safe per-exam snapshot; no raw feedback or grade data."""
    earliest = today if allocated else today + timedelta(days=1)
    return {**context, **evidence(context, records, today),
            "phase": phase((date.fromisoformat(context["exam_date"]) - today).days),
            "preparation_status": decision.preparation, "knowledge_status": decision.knowledge,
            "reason": reason, "allocated_minutes": allocated,
            "next_study_date": (today.isoformat() if allocated else
                next_review(context, today, records, feedback, band, cap, rest_day, earliest))}


def no_session_reason(reasons):
    """Single reason where possible; mixed exams retain their own explanations."""
    unique = set(reasons)
    return next(iter(unique)) if len(unique) == 1 else "no_eligible_sessions"
