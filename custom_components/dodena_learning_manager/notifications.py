"""Scheduled, bounded family notifications; never create learning assignments."""
from datetime import time
import logging
import re

from .models import digest, exam_events
from .feedback.history import latest_for, workload_factor
from .planning.phases import phase, PHASES
from .providers.companion import conflicts, same_target
from .providers.signal import (child_settings, parent_settings, uses_app,
                               child_signal_target, parent_signal_targets)
from .task_sync import TaskSync
from .providers.phase6 import planned_lines as phase6_lines

_LOGGER = logging.getLogger(__name__)
DEFAULTS = {
    "exam_reminders": False, "remind_children": True, "remind_parents": True,
    "reminder_days": "21, 14, 7, 3, 1", "reminder_time": "18:00",
    "after_school_summary": False, "evening_children": True, "evening_parents": True,
    "evening_time": "19:00", "positive_summary": False,
}


def settings(config):
    return {**DEFAULTS, **config.get("notifications", {})}


def validated(values):
    """Normalize settings; reject unsafe or ambiguous schedules."""
    result = {**DEFAULTS, **values}
    if any(type(result[key]) is not bool for key,value in DEFAULTS.items() if isinstance(value,bool)):
        raise ValueError("Invalid notification switch")
    for key in ("reminder_time", "evening_time"):
        value = result[key]
        if not isinstance(value, str) or not re.fullmatch(r"(?:1[6-9]|20):[0-5][0-9](?::00)?", value):
            raise ValueError("Invalid notification time")
        if time.fromisoformat(value) > time(20,30):
            raise ValueError("Invalid notification time")
        result[key] = value[:5]
    raw = result["reminder_days"]
    if not isinstance(raw, str) or not re.fullmatch(r"\s*\d{1,2}(?:\s*,\s*\d{1,2})*\s*", raw):
        raise ValueError("Invalid reminder days")
    days = sorted({int(x) for x in raw.split(",")}, reverse=True)
    if not days or any(not 1 <= x <= 21 for x in days):
        raise ValueError("Invalid reminder days")
    result["reminder_days"] = ", ".join(map(str,days))
    return {key: result[key] for key in DEFAULTS}


def due(now, configured):
    return time.fromisoformat(configured) <= now.time() < time(21)


def child_target(manager, profile):
    target = profile.get("notify", "")
    if not uses_app(child_settings(profile)) or target == "notify.signal":
        return ""
    others = [p for p in manager.config["children"] if p["id"] != profile["id"]]
    return target if target and not conflicts(manager.hass, target, others, manager.config.get("parents", [])) else ""



def child_targets(manager, profile):
    app = child_target(manager, profile)
    signal = child_signal_target(manager.config, profile)
    return [target for target in (app, signal) if target]


def parent_targets(manager):
    result = []
    for target in manager.config.get("parents", []) if uses_app(parent_settings(manager.config)) else []:
        if target != "notify.signal" and not conflicts(manager.hass, target, manager.config["children"]) and not any(
                same_target(manager.hass, target, old) for old in result):
            result.append(target)
    return result + parent_signal_targets(manager.config)


def format_lines(lines, limit, bullet=True):
    result = []
    for index, line in enumerate(lines):
        value = ("• " if bullet else "") + line
        if len("\n".join(result + [value])) > limit - 60:
            result.append(f"… {len(lines)-index} weitere Einträge; bitte die To-do-Listen prüfen.")
            break
        result.append(value)
    return "\n".join(result)


async def study_lines(manager, profile, now):
    """Only confirmed, owned, currently open learning tasks, not school homework."""
    items = await manager.api.todos(profile["todo"], True)
    sync = TaskSync(manager.api, manager.store, manager.entry.entry_id, profile)
    today = now.date().isoformat()
    result = []
    for key, record in sync.scoped_records().items():
        if record["exam_day"] <= today:
            continue
        item = sync.find(items, key)
        if item and item["status"] == "needs_action" and str(item.get("due") or record["due"])[:10] <= today:
            result.append(item["summary"][:240])
    result.extend(phase6_lines(profile,sync.state,now.date()))
    return result


def exam_line(profile, state, exam, now, *, parent=False):
    days = (exam.start.date() - now.date()).days
    label = f"{exam.study_subject[:120]} am {exam.start:%d.%m.%Y} – in {days} " + ("Tag" if days == 1 else "Tagen") + "."
    feedback = latest_for(profile, {**state, "records": state.get("records", {})}, exam.key,
                          digest(exam.study_subject, exam.details), now.date())
    if (state.get("budget_day") == now.date().isoformat() and (state.get("overload") or state.get("rest_day"))) or workload_factor(profile,state,now.date()) < 1:
        hint = "Heute keine zusätzliche Arbeit aufgrund dieser Erinnerung; Belastung beachten."
    elif feedback and feedback["answer"] == "secure":
        hint = ("Lernstoff laut Rückmeldung sicher; nur geplante Wiederholungen." if parent else
                "Du hast Sicherheit zurückgemeldet. Nur die geplanten Wiederholungen berücksichtigen.")
    elif feedback and feedback["answer"] == "help":
        hint = "Bei offenen Fragen Unterstützung nutzen."
    elif feedback and feedback["answer"] == "practice":
        hint = "Geplante Übungen auf unsichere Themen konzentrieren."
    else:
        hint = f"Lernphase: {PHASES[phase(days)]}. Maßgeblich ist der Lernplan; keine Zusatzaufgabe durch diese Erinnerung."
    return label + " " + hint


class FamilyNotifications:
    def __init__(self, manager):
        self.manager = manager

    async def tick(self, now):
        manager = self.manager
        cfg = settings(manager.config)
        if cfg["after_school_summary"] and time(11) <= now.time() < time(18,30):
            await self.after_school(now)
        if cfg["exam_reminders"] and due(now, cfg["reminder_time"]):
            await self.reminders(now, cfg)

    async def after_school(self, now):
        manager = self.manager
        today = now.date().isoformat()
        for profile in manager.config["children"]:
            targets = child_targets(manager, profile)
            state = manager.store.data["children"].get(profile["id"], {})
            scope = "after_school:" + profile["id"]
            if not profile.get("notify_after_school",True) or state.get("afternoon") != today:
                continue
            pending = [t for t in targets if not manager.has_receipt(today, scope, t)]
            if not pending:
                continue
            try:
                lines = await study_lines(manager, profile, now)
            except Exception as exc:
                _LOGGER.warning("After-school summary deferred (%s)", type(exc).__name__)
                continue
            for target in pending:
                await manager.send_once(today, scope, target, "📚 Dein Lernplan für heute",
                                        format_lines(lines, 2800), profile=profile, now=now)

    async def reminders(self, now, cfg):
        manager = self.manager
        today = now.date().isoformat()
        days = {int(x) for x in cfg["reminder_days"].split(",")}
        sections, failures = [], []
        parents = parent_targets(manager) if cfg["remind_parents"] else []
        parents_pending = any(not manager.has_receipt(today,"exam_parents",t) for t in parents)
        for profile in manager.config["children"]:
            targets = child_targets(manager, profile) if cfg["remind_children"] and profile.get("notify_exam_reminders",True) else []
            scope = "exam_child:" + profile["id"]
            child_pending = [t for t in targets if not manager.has_receipt(today,scope,t)]
            if not (child_pending or parents_pending):
                continue
            try:
                exams = exam_events(await manager.api.calendar(profile["exams"], now.date(), now.tzinfo, 22),
                                    profile["exams"], now.tzinfo, profile["provider"])
            except Exception as exc:
                _LOGGER.warning("Exam reminder source unavailable (%s)", type(exc).__name__)
                failures.append(profile["name"])
                continue
            state = manager.store.data["children"].get(profile["id"], {})
            matching = [e for e in exams if (e.start.date()-now.date()).days in days]
            lines = [exam_line(profile,state,e,now) for e in matching]
            for target in child_pending:
                await manager.send_once(today,scope,target,"📚 Deine bevorstehenden Prüfungen",
                                        format_lines(lines,2800),profile=profile,now=now)
            if lines:
                limit = max(120, 3100 // max(1,len(manager.config["children"])) - 70)
                sections.append(profile["name"] + ":\n" + format_lines([exam_line(profile,state,e,now,parent=True) for e in matching],limit))
        if failures and now.time() < time(20,30):
            return
        if failures:
            sections.append("Prüfungsdaten nicht verfügbar: " + ", ".join(failures))
        for target in parents:
            await manager.send_once(today,"exam_parents",target,"📚 Bevorstehende Schulprüfungen",
                                    format_lines(sections,3500,bullet=False),now=now)
