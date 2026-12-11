"""Pure planning helpers; task identity persists while a session is unfinished."""
from datetime import timedelta
from ..models import digest
from .phases import phase, instruction, PHASES

GAP_HINT = "Offene Themen aus der vorherigen Phase gezielt berücksichtigen."


def active_exams(exams, today):
    return [(e,p) for e in exams if (p:=phase((e.start.date()-today).days)) is not None]


def task_fields(exam, p, count, minutes, due, gap=False, lesson_hint=""):
    action, hint = instruction(exam,p,count)
    title = f"Lernen: {exam.study_subject[:75]} – {action} ({minutes} min)"[:240]
    details = f"Prüfung: {exam.title}\nTermin: {exam.start:%d.%m.%Y}\nPhase: {PHASES[p]}\n{hint}"
    if exam.subject:
        details += "\nFach: " + exam.subject
    if exam.kind:
        details += "\nArt: " + exam.kind
    if exam.details:
        details += "\nAngaben zur Prüfung: " + exam.details
    if gap:
        details += "\n" + GAP_HINT
    if lesson_hint:
        details += "\n" + lesson_hint
    return {"title":title,"details":details,"minutes":minutes,"due":due.isoformat(),"exam":exam.key,"exam_day":exam.start.date().isoformat(),"phase":p,"gap":gap}


def task_key(exam, p, today, target):
    return digest(exam.key,p,today.isoformat(),target)
