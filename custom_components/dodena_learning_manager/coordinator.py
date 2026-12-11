"""Scheduled family planning and evening summaries, serialized per entry."""
import asyncio
import logging
from datetime import timedelta, time
from homeassistant.util import dt as dt_util
from homeassistant.helpers.event import async_track_time_interval, async_track_time_change
from .models import exam_events, source_stage, text
from .providers.ha import HomeAssistantProvider
from .providers.homework import HomeworkPolicy, assess_homework, accounted_effort
from .planning.budget import school_day, daily_budget
from .planning.daily import GAP_HINT, active_exams, allocate, task_fields, task_key
from .task_sync import TaskSync
from .grades.book import prioritize, new_book

_LOGGER = logging.getLogger(__name__)


def lesson_hint(exam, lessons, today, tz):
    from .models import instant, cancelled
    import re
    # Only use a whole subject token explicitly present in both titles.
    subjects = set(re.findall(r"\w+", exam.study_subject.casefold())) - {"arbeit","prüfung","klassenarbeit","test","ka","klausur"}
    for lesson in lessons:
        title = text(lesson.get("summary"))
        if cancelled(title) or not subjects.intersection(re.findall(r"\w+",title.casefold())):
            continue
        start = instant(lesson.get("start"),tz)
        if start.date() == today + timedelta(days=1) and start < exam.start:
            return "Für den nächsten Fachunterricht offene Fragen vorbereiten."
    return ""


class LearningManager:
    def __init__(self,hass,entry,store):
        self.hass, self.entry, self.store = hass,entry,store
        self.config = dict(entry.options or entry.data)
        self.api = HomeAssistantProvider(hass)
        self.lock = asyncio.Lock()
        self.unsubs = []
        self.stopping = False

    def start(self):
        self.unsubs.append(async_track_time_interval(self.hass,self.tick,timedelta(minutes=5)))
        for hour,minute in ((6,30),(19,0)):
            self.unsubs.append(async_track_time_change(self.hass,self.tick,hour=hour,minute=minute,second=0))
        self.hass.async_create_task(self.tick(dt_util.now()))

    async def stop(self):
        self.stopping = True
        for unsub in self.unsubs:
            unsub()
        async with self.lock:
            pass

    async def tick(self,_now):
        if self.stopping or self.lock.locked():
            return
        async with self.lock:
            now = dt_util.now()
            if self.stopping:
                return
            if time(6,30) <= now.time() < time(18,30):
                for profile in self.config["children"]:
                    if self.stopping:
                        break
                    try:
                        await self.plan_if_due(profile,now)
                    except Exception as exc:
                        # Do not log school content, names, notification text or exceptions carrying them.
                        _LOGGER.warning("Planning skipped or interrupted for profile %s (%s)",profile["id"][:8],type(exc).__name__)
            if time(19) <= now.time() < time(21) and not self.stopping:
                try:
                    await self.evening(now)
                except Exception as exc:
                    _LOGGER.warning("Evening summary interrupted (%s)",type(exc).__name__)

    async def plan_if_due(self,profile,now):
        today = now.date()
        key = today.isoformat()
        state = self.store.child(profile)
        # On config changes, replan once without resetting ownership or completion history.
        from .models import digest
        import json
        fingerprint = digest("homework-v2", json.dumps(profile,sort_keys=True))
        if state.get("config") != fingerprint:
            state.pop("morning",None)
            state.pop("afternoon",None)
            state["config"] = fingerprint
        first = state.get("morning") != key
        if not first and state.get("afternoon") == key:
            return
        if not first and now.time() < time(11):
            return
        lessons = await self.api.calendar(profile["timetable"],today,now.tzinfo,2)
        long,end = school_day(lessons,today,now.tzinfo)
        ready = now >= end + timedelta(minutes=30) if end else now.time() >= time(15,30)
        if not first and not ready:
            return
        await self.plan(profile,now,lessons,long)
        state["morning"] = key
        if ready:
            state["afternoon"] = key
        await self.store.save()

    async def plan(self,profile,now,lessons,long,reset_homework=False):
        today,tz = now.date(),now.tzinfo
        iso = today.isoformat()
        # All sources must be valid before any To-do or ledger mutation.
        with source_stage("exam_source_failed"):
            exams = exam_events(await self.api.calendar(profile["exams"],today,tz,22),profile["exams"],tz,profile["provider"])
        with source_stage("personal_todo_source_failed"):
            items = await self.api.todos(profile["todo"],True)
        with source_stage("homework_source_failed"):
            policy = HomeworkPolicy.from_profile(profile)
            homework = assess_homework(profile["provider"],await self.api.homework(profile),items,today,tz,policy)
        sync = TaskSync(self.api,self.store,self.entry.entry_id,profile)
        await sync.observe(items,today)
        await self.cleanup_old_targets(profile, sync)
        if sync.state.get("spent_day") != iso:
            sync.state.update(spent_day=iso, spent_sessions={})
        spent_sessions = sync.state.setdefault("spent_sessions", {})
        spent_sessions.update({key: r["minutes"] for key, r in sync.scoped_records().items()
                               if r.get("completed_on") == iso})
        spent = sum(spent_sessions.values())
        await self.store.save()
        active = active_exams(exams,today)
        phases = {e.key:p for e,p in active}
        known = {e.key:e for e in exams}
        missing = sync.state["missing"]
        gaps = set()
        for key,r in list(sync.scoped_records().items()):
            exam_id = r["exam"]
            if exam_id in known:
                missing.pop(exam_id,None)
            else:
                missing.setdefault(exam_id,iso)
            expired = r["exam_day"] <= iso
            changed = exam_id in known and phases.get(exam_id) != r["phase"]
            absent_confirmed = exam_id not in known and missing[exam_id] < iso
            if expired or changed or absent_confirmed:
                if changed and not r.get("completed_on") and not r.get("dismissed"):
                    gaps.add(exam_id)
                await sync.delete(key)
        # Invalidate estimates from the old policy, never the task ledger.
        accounted_effort(sync.state, profile, policy, homework, today, reset_homework)
        records = sync.scoped_records()
        budget = daily_budget(profile,today,long)
        sync.state.update(budget_day=iso, budget=budget, long_day=long, budget_timetable=profile["timetable"])
        available = max(0,budget-sync.state["effort"]-spent)
        # Retained tasks from temporarily missing exams or unconfirmed cleanup
        # can still be due today. Reserve their time instead of overbooking.
        retained = {k: r for k, r in records.items()
                    if not r.get("completed_on") and not r.get("dismissed")
                    and phases.get(r["exam"]) != r["phase"]}
        reserved = 0
        for key, record in retained.items():
            item = sync.find(items, key)
            observed_due = str((item or {}).get("due") or record["due"])[:10]
            if min(record["due"], observed_due) <= iso:
                reserved += record["minutes"]
        available = max(0, available - reserved)
        blocked_exams = {r["exam"] for r in retained.values()}
        candidates = []
        for exam,p in active:
            if exam.key in blocked_exams:
                continue
            relevant = [r for r in records.values() if r["exam"]==exam.key and r["phase"]==p]
            if any(r.get("completed_on")==iso or (r.get("dismissed") and r["due"]==iso) for r in relevant):
                continue
            candidates.append((exam,p))
        # Prioritize the nearest exam while respecting the daily budget.
        if profile.get("grade_planning", False):
            candidates = prioritize(candidates, sync.state.get("grade_book", new_book()), today)
        allocations = allocate(candidates,available)
        for exam,p in active:
            related = [(k,r) for k,r in sync.scoped_records().items() if r["exam"]==exam.key and r["phase"]==p]
            pending = [(k,r) for k,r in related if not r.get("completed_on") and not r.get("dismissed")]
            count = sum(bool(r.get("completed_on")) for _,r in related)
            minutes = allocations.get(exam.key,0)
            if pending:
                # At most one unfinished session per exam. Carry it instead of copying.
                key,r = min(pending,key=lambda pair:pair[1]["due"])
                if not minutes:
                    # Defer rather than piling up extra work. On exam day the
                    # previous phase will be removed instead of studied late.
                    # An unconfirmed creation must not be retried without budget.
                    if r.get("uid"):
                        await sync.upsert(key,{**r,"due":(today+timedelta(days=1)).isoformat()},today)
                    continue
            elif minutes:
                key = task_key(exam,p,today,profile["todo"])
            else:
                continue
            # A repeated plan must not erase the previous-phase reminder from
            # an unfinished task, including records from older releases.
            gap = exam.key in gaps or (bool(pending) and (
                r.get("gap", False) or GAP_HINT in r.get("details", "").splitlines()))
            fields = task_fields(exam,p,count,minutes,today,gap,lesson_hint(exam,lessons,today,tz))
            await sync.upsert(key,fields,today)
        live_exam_ids = {r["exam"] for r in sync.records.values()}
        sync.state["missing"] = {k:v for k,v in missing.items() if k in live_exam_ids}
        await self.store.save()
        return {"budget_minutes": budget, "homework_minutes": sync.state["effort"],
                "completed_minutes": spent, "reserved_minutes": reserved,
                "available_minutes": available, "upcoming_exams": len(active),
                "allocated_minutes": sum(allocations.values()),
                "homework_counts": homework.counts,
                "homework_current_minutes": homework.minutes,
                "homework_deducted": policy.deduct,
                "homework_max_age": policy.max_age,
                "homework_include_undated": policy.include_undated,
                "planning_reason": ("allocated" if allocations else
                    "no_upcoming_exams" if not active else
                    "homework_budget_exhausted" if available < 5 and sync.state["effort"] > 0 and budget-sync.state["effort"] < 5 else
                    "insufficient_budget" if available < 5 else "no_eligible_sessions")}

    async def cleanup_old_targets(self, profile, sync):
        """Only remove confirmed open owned tasks from an unassigned old target."""
        protected = {p[k] for p in self.config["children"] for k in ("todo", "homework", "exams", "timetable")}
        targets = {r["target"] for r in sync.records.values()} - protected
        for target in sorted(targets):
            previous = TaskSync(self.api, self.store, self.entry.entry_id, {**profile, "todo": target})
            try:
                for key, record in list(previous.scoped_records().items()):
                    if not record.get("uid") or record.get("completed_on"):
                        continue
                    item = previous.find(await self.api.todos(target, True), key)
                    if item and item["status"] == "needs_action":
                        await previous.delete(key, open_only=True)
            except Exception as exc:
                _LOGGER.warning("Old target cleanup deferred (%s)", type(exc).__name__)

    async def open_tasks(self,profile,now):
        today = now.date()
        items = await self.api.todos(profile["todo"])
        sync = TaskSync(self.api,self.store,self.entry.entry_id,profile)
        lines = []
        for key,record in sync.scoped_records().items():
            if record["exam_day"] <= today.isoformat():
                continue
            item = sync.find(items,key)
            if item and item["status"] == "needs_action" and str(item.get("due") or record["due"])[:10] <= today.isoformat():
                lines.append(text(item["summary"]))
        homework = assess_homework(profile["provider"],await self.api.homework(profile),items,today,now.tzinfo,HomeworkPolicy.from_profile(profile), evening=True)
        lines.extend("Hausaufgabe: "+h.title for h in homework.items)
        return lines

    async def send_once(self,date_key,scope,target,title,message):
        receipts = self.store.data["sent"].setdefault(date_key,{})
        key = scope+"|"+target
        if key in receipts:
            return
        if message:
            try:
                await self.api.notify(target,title,message)
            except Exception as exc:
                _LOGGER.warning("Notification not confirmed (%s)",type(exc).__name__)
                return
        receipts[key] = True
        await self.store.save()

    async def evening(self,now):
        today = now.date().isoformat()
        self.store.data["sent"] = {k:v for k,v in self.store.data["sent"].items() if k >= (now.date()-timedelta(days=7)).isoformat()}
        sections = []
        failures = []
        for profile in self.config["children"]:
            try:
                lines = await self.open_tasks(profile,now)
            except Exception:
                failures.append(profile["name"])
                continue
            body = format_lines(lines, 2800)
            if lines:
                parent_budget = max(120, 3100 // max(1, len(self.config["children"])) - 70)
                sections.append(profile["name"] + ":\n" + format_lines(lines, parent_budget))
            if profile.get("notify"):
                await self.send_once(today,profile["id"],profile["notify"],"📚 Heute noch offen",body)
        if failures and now.time() < time(20,30):
            return  # try again for a complete family summary
        if failures:
            sections.append("Daten nicht verfügbar: "+", ".join(failures))
        message = format_lines(sections,3500,bullet=False)
        for target in self.config.get("parents",[]):
            await self.send_once(today,"parents",target,"📚 Schulischer Tagesabschluss",message)


def format_lines(lines,limit,bullet=True):
    result=[]
    for index,line in enumerate(lines):
        value=("• " if bullet else "")+line
        if len("\n".join(result+[value])) > limit-60:
            result.append(f"… {len(lines)-index} weitere Einträge; bitte die To-do-Listen prüfen.")
            break
        result.append(value)
    return "\n".join(result)
