"""Scheduled family planning and evening summaries, serialized per entry."""
import asyncio
import logging
import json
from datetime import datetime, timedelta, time
from homeassistant.core import callback
from homeassistant.util import dt as dt_util
from homeassistant.helpers.event import (async_call_later, async_track_state_change_event,
                                         async_track_time_interval, async_track_time_change)
from .models import source_stage, text, digest
from .providers.ha import HomeAssistantProvider
from .providers.homework import HomeworkPolicy, assess_homework, accounted_effort
from .providers.homework_due import infer_deadlines, deadline_summary
from .providers.homework_copy import sync_copy_deadlines
from .providers.phase6 import (
    refresh as refresh_phase6, reconcile_effort as reconcile_phase6_effort,
    plan_remaining as plan_phase6, planned_lines as phase6_lines, binding as phase6_binding,
    current_state as phase6_state, planned_minutes as phase6_minutes,
)
from .providers.screen_time import apply_week as apply_screen_time
from .planning.fairness import order, record_deferrals
from .planning.budget import school_day
from .planning.pedagogy import day_plan, allocate_needs, level_for, LEVEL_HINTS, needs_homework_source, home_fraction, SCHOOL_TIME_POLICY
from .feedback.history import latest_for, workload_factor
from .planning.preparation import context_for, decide, report, no_session_reason
from .feedback.manager import FeedbackManager, EVENT
from .planning.daily import GAP_HINT, active_exams, task_fields, task_key
from .task_sync import TaskSync
from .grades.book import prioritize, new_book
from .diagnostics import afternoon_time, run_plan, activity, notification_result, family_notification_result, refresh_progress
from .notifications import FamilyNotifications, settings, due, child_targets, parent_targets, format_lines
from .providers.companion import same_target
from .providers.signal import notify as deliver_notification
from .journal.core import managed_effort, sync_records, reconcile_manual_effort, records_for, snapshot, METHODS
from .journal.planning import assess as assess_journal
from .journal.statistics import preferred_method
from .fulfillment import (homework_observation, select_sample, prune, cover, source_key, unfinished,
                          data_for as fulfillment_data, options as fulfillment_options)
from .grade_reporting import synchronize as synchronize_grades
from .weekly_preview import build_preview
from .obligation_notifications import notify_obligations

_LOGGER = logging.getLogger(__name__)
LIST_DELAY = 5      # seconds in which several changes of a personal list are collected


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
        self.changed_lists = set()
        self.cancel_reading = None
        self.feedback = FeedbackManager(self)
        self.notifications = FamilyNotifications(self)

    def start(self):
        self.unsubs.append(self.hass.bus.async_listen(EVENT, self.feedback.on_event))
        self.unsubs.append(async_track_time_interval(self.hass,self.tick,timedelta(minutes=5)))
        self.unsubs.append(async_track_state_change_event(
            self.hass,[profile["todo"] for profile in self.config["children"]],self.list_changed))
        cfg = settings(self.config)
        times = {(5,0), (6,30), *(tuple(map(int,cfg[k].split(":"))) for k in ("reminder_time","evening_time"))}
        for hour,minute in sorted(times):
            self.unsubs.append(async_track_time_change(self.hass,self.tick,hour=hour,minute=minute,second=0))
        self.hass.async_create_task(self.tick(dt_util.now()))

    async def stop(self):
        self.stopping = True
        for unsub in self.unsubs:
            unsub()
        if self.cancel_reading:
            self.cancel_reading()
        async with self.lock:
            pass

    @callback
    def list_changed(self,event):
        """A task was checked off, for example: do not wait for the next regular reading."""
        state = event.data["new_state"]
        if self.stopping or state is None or state.state in ("unavailable","unknown"):
            return
        self.changed_lists.add(event.data["entity_id"])
        if self.cancel_reading is None:
            self.cancel_reading = async_call_later(self.hass,LIST_DELAY,self.read_changed_lists)

    async def read_changed_lists(self,_now):
        self.cancel_reading = None
        async with self.lock:
            changed,self.changed_lists = self.changed_lists,set()
            for profile in self.config["children"]:
                if self.stopping:
                    return
                if profile["todo"] not in changed:
                    continue
                now = dt_util.now()
                try:
                    items = await self.feedback.poll(profile,now)
                    await refresh_progress(self,profile,now,items)
                    await self.refresh_obligations(profile,now,force=True)
                except Exception as exc:
                    _LOGGER.warning("Reading a changed personal list was interrupted (%s)",type(exc).__name__)

    async def tick(self,_now):
        if self.stopping or self.lock.locked():
            return
        async with self.lock:
            now = dt_util.now()
            if self.stopping:
                return
            # Poll feedback independently of planning slots, including after school.
            try:
                await self.feedback.prune_inactive(now)
            except Exception as exc:
                _LOGGER.warning("Feedback retention interrupted (%s)", type(exc).__name__)
            for profile in self.config["children"]:
                if self.stopping:
                    return
                phase6_read_ok=True
                if phase6_binding(profile):
                    try:
                        changed = await refresh_phase6(self,profile,now)
                        state = self.store.child(profile)
                        pending = phase6_state(profile,state,now.date()).get("initial_plan_pending",False)
                        if ((changed or pending) and state.get("morning") == now.date().isoformat()
                                and time(6,30) <= now.time() < time(18,30)):
                            await run_plan(self,profile,now,"feedback",allow_new=False,phase6_recovery=pending)
                    except Exception as exc:
                        phase6_read_ok=False
                        _LOGGER.warning("Optional phase6 synchronization interrupted (%s)", type(exc).__name__)
                try:
                    items = await self.feedback.poll(profile, now)
                    await refresh_progress(self,profile,now,items)
                except Exception as exc:
                    _LOGGER.warning("Feedback polling interrupted (%s)", type(exc).__name__)
                obligations_read_ok=True
                try:
                    await self.refresh_obligations(profile,now)
                except Exception as exc:
                    obligations_read_ok=False
                    _LOGGER.warning("Fulfillment source unavailable (%s)",type(exc).__name__)
                try:
                    combined=fulfillment_options(profile)["mode"]=="combined"
                    # Source failures prevent new writes, not readback of earlier attempts.
                    await apply_screen_time(self,profile,now,
                                            allow_write=phase6_read_ok and (obligations_read_ok or not combined))
                except Exception as exc:
                    _LOGGER.warning("Screen time synchronization interrupted (%s)",type(exc).__name__)
            if time(6,30) <= now.time() < time(18,30):
                for profile in self.config["children"]:
                    if self.stopping:
                        break
                    try:
                        await self.plan_if_due(profile,dt_util.now())
                    except Exception as exc:
                        # Do not log school content, names, notification text or exceptions carrying them.
                        _LOGGER.warning("Planning skipped or interrupted for profile %s (%s)",profile["id"][:8],type(exc).__name__)
            now = dt_util.now()
            if not self.stopping:
                # Retention also covers profiles that are no longer active.
                if any([sync_records(state,now.date()) for state in self.store.data["children"].values()]):
                    await self.store.save()
                try:
                    await self.notifications.tick(now)
                    await notify_obligations(self,now)
                except Exception as exc:
                    _LOGGER.warning("Scheduled notification interrupted (%s)",type(exc).__name__)
            if due(now, settings(self.config)["evening_time"]) and not self.stopping:
                try:
                    await self.evening(now)
                except Exception as exc:
                    _LOGGER.warning("Evening summary interrupted (%s)",type(exc).__name__)

    async def refresh_obligations(self,profile,now,*,force=False):
        state=self.store.child(profile)
        data=fulfillment_data(state,now.date())
        last=data.get('last_poll',0)
        # A fresh read before Monday's limit calculation, and bounded polling
        # throughout the day to observe actual homework completion.
        if force or not last or now.timestamp()-last>=1800 or now.date().isoformat()!=data.get('poll_day'):
            try:
                items=await self.api.todos(profile['todo'],True)
                sync=TaskSync(self.api,self.store,self.entry.entry_id,profile)
                await sync.observe(items,now.date())
                source=await self.api.homework(profile) if needs_homework_source(profile) else []
                inferred,cache=await infer_deadlines(self.api,profile,source,now.date(),now.tzinfo,state.get('homework_deadlines',{}))
                homework_observation(profile,state,source,items,inferred,now.date(),now.tzinfo)
                state['homework_deadlines']=cache
                await self.apply_homework_deadlines(profile,state,source,inferred,items,now)
                await self.observe_empty_plan(profile,state,now)
                data.update(last_poll=now.timestamp(),poll_day=now.date().isoformat(),poll_ok=True)
                await self.store.save()
            except Exception:
                data['poll_ok']=False
                data.pop('last_poll',None)     # try again with the next tick
                await self.store.save()
                raise
        changed=synchronize_grades(profile,state,now.date())
        changed=select_sample(profile,state,now.date()) or changed
        changed=prune(state,now.date()) or changed
        if changed:
            await self.store.save()

    async def observe_empty_plan(self,profile,state,now):
        """Verify a task-free CURRENT day if no scheduled plan was confirmed.

        A late read may establish absence of today's preparation obligations;
        it never invents historical coverage or performs a new planning run.
        The caller has already successfully read/reconciled the personal list.
        """
        today=now.date()
        iso=today.isoformat()
        data=fulfillment_data(state,today)
        scope=source_key(profile)
        if (now.time()<time(18,30) or data['coverage'].get(iso,{}).get('plan')==scope
                or any(row['source']==scope and row['category']=='learning' and row['due']==iso
                       and row['status'] not in ('completed','excused') for row in data['rows'].values())):
            return
        try:
            exams=await self.api.exams(profile,today,now.tzinfo)
        except Exception as exc:
            _LOGGER.debug("Task-free day could not be verified (%s)",type(exc).__name__)
            return
        if not active_exams(exams,today):
            cover(profile,state,today,'plan')

    async def apply_homework_deadlines(self,profile,state,source,inferred,items,now):
        """Correct existing personal copies independently of planning slots."""
        # The copy synchronizer verifies identity, ownership and readback.
        count=await sync_copy_deadlines(self.api,self.store,profile,source,inferred,now.date(),now.tzinfo)
        fresh=await self.api.todos(profile['todo'],True) if inferred else items
        state['homework_due_diagnostics']={
            **deadline_summary(profile,source,inferred,fresh),
            'updated':count,'at':now.isoformat(),
        }
        return count

    async def plan_if_due(self,profile,now):
        if not time(6,30) <= now.time() < time(18,30):
            return
        today = now.date()
        key = today.isoformat()
        state = self.store.child(profile)
        # On config changes, replan once without resetting ownership or completion history.
        planning_profile = {k:v for k,v in profile.items() if k not in ("notify_exam_reminders","notify_after_school","notify_evening_summary","advanced","signal")}
        planning_profile["advanced"]={k:profile.get("advanced",{}).get(k) for k in ("adaptive_budget","exceptions")}
        fingerprint = digest(SCHOOL_TIME_POLICY, "pedagogy-v5-phase6" if phase6_binding(profile) else "pedagogy-v4",
                             json.dumps(planning_profile,sort_keys=True))
        if state.get("config") != fingerprint:
            state.pop("morning",None)
            state.pop("afternoon",None)
            state.pop("preview",None)
            state["config"] = fingerprint
        first = state.get("morning") != key
        if not first and state.get("afternoon") == key:
            return
        if not first and now.time() < time(11):
            return
        try:
            lessons = await self.api.calendar(profile["timetable"],today,now.tzinfo,2)
            long,_ = school_day(lessons,today,now.tzinfo)
            scheduled = afternoon_time(profile,now,lessons)
        except Exception:
            diag = state.setdefault("diagnostics",{})
            diag.update(status="error",trigger="morning" if first else "afternoon",
                        started=now.isoformat(),reason="timetable_source_failed")
            diag.pop("result",None)
            if first or (state.get("next_afternoon","")[:10] == key and now >= datetime.fromisoformat(state["next_afternoon"])):
                trigger = diag["trigger"]
                diag.setdefault("last",{})[trigger] = now.isoformat()
                diag.setdefault("last_status",{})[trigger] = "error"
            await self.store.save()
            await activity(self,profile,"Lernplanung fehlgeschlagen: timetable_source_failed")
            raise
        if state.get("next_afternoon") != scheduled.isoformat():
            state["next_afternoon"] = scheduled.isoformat()
            await self.store.save()
        ready = now >= scheduled
        if not first and not ready:
            return
        result = await run_plan(self,profile,now,"morning" if first else "afternoon",lessons,long)
        if result.get("unconfirmed_writes") or result.get("unconfirmed_cleanup"):
            return  # retry reconciliation in the next scheduled tick
        state["morning"] = key
        if ready:
            state["afternoon"] = key
            state["diagnostics"]["last"]["afternoon"] = now.isoformat()
            state["diagnostics"]["last_status"]["afternoon"] = "ok"
        await self.store.save()

    async def plan(self,profile,now,lessons,long,reset_homework=False,allow_new=True,phase6_recovery=False):
        today,tz = now.date(),now.tzinfo
        iso = today.isoformat()
        # All sources must be valid before any To-do or ledger mutation.
        with source_stage("exam_source_failed"):
            exams = await self.api.exams(profile,today,tz)
        with source_stage("personal_todo_source_failed"):
            items = await self.api.todos(profile["todo"],True)
        with source_stage("homework_source_failed"):
            policy = HomeworkPolicy.from_profile(profile)
            source = await self.api.homework(profile) if needs_homework_source(profile) else []
            state = self.store.child(profile)
            inferred, deadline_cache = await infer_deadlines(self.api,profile,source,today,tz,state.get("homework_deadlines",{}))
            homework = assess_homework(profile["provider"],unfinished(profile,state,source),items,today,tz,policy,inferred=inferred)
            state["homework_deadlines"] = deadline_cache
        sync = TaskSync(self.api,self.store,self.entry.entry_id,profile)
        await sync.observe(items,today)
        homework_observation(profile,sync.state,source,items,inferred,today,tz)
        copied_deadlines = await self.apply_homework_deadlines(profile,sync.state,source,inferred,items,now)
        await self.cleanup_old_targets(profile, sync, today)
        if sync.state.get("spent_day") != iso:
            sync.state.update(spent_day=iso, spent_sessions={})
        spent_sessions = sync.state.setdefault("spent_sessions", {})
        spent_sessions.update({key: managed_effort(r) for key, r in sync.records.items()
                               if r.get("completed_on") == iso})
        reconcile_manual_effort(spent_sessions, sync.state, today)
        reconcile_phase6_effort(spent_sessions, sync.state, today)
        spent = sum(spent_sessions.values())
        await self.store.save()
        active = active_exams(exams,today)
        phases = {e.key:p for e,p in active}
        known = {e.key:e for e in exams}
        missing = sync.state["missing"]
        gaps = set()
        cleanup_pending = set()
        cutoff = (today-timedelta(days=90)).isoformat()
        for key,r in list(sync.scoped_records().items()):
            exam_id = r["exam"]
            # Completed sessions are evidence for spaced learning and feedback.
            # Keep completed list items; prune only old local ownership records.
            if r.get("completed_on"):
                if r["exam_day"] < cutoff:
                    del sync.records[key]
                continue
            if r.get("attempted") and not r.get("uid") and r["exam_day"] < cutoff:
                # Old unresolved creates are kept as tombstones for 90 days;
                # do not permanently block later school terms.
                del sync.records[key]
                continue
            if exam_id in known:
                missing.pop(exam_id,None)
            else:
                missing.setdefault(exam_id,iso)
            expired = r["exam_day"] <= iso
            changed = exam_id in known and phases.get(exam_id) != r["phase"]
            absent_confirmed = exam_id not in known and missing[exam_id] < iso
            if expired or changed or absent_confirmed:
                if changed and not r.get("dismissed"):
                    gaps.add(exam_id)
                await sync.delete(key, open_only=True,today=today)
                if key in sync.records:
                    cleanup_pending.add(key)
        # Invalidate estimates from the old policy, never the task ledger.
        accounted_effort(sync.state, profile, policy, homework, today, reset_homework)
        records = sync.scoped_records()
        day = day_plan(profile,today,lessons,tz,active,sync.state)
        factor = workload_factor(profile,sync.state,today)
        budget = min(day.guide, int(day.guide*factor))
        ceiling = min(day.ceiling, int(day.ceiling*factor))
        sync.state.update(budget_day=iso, budget=budget, ceiling=ceiling, long_day=long,
                          budget_timetable=profile["timetable"], budget_profile=digest(json.dumps(profile,sort_keys=True)),
                          school_minutes=day.school_minutes,
                          timetable_fallback=day.timetable_fallback, rest_day=day.rest,
                          budget_school_time_policy=SCHOOL_TIME_POLICY)
        effort = sync.state["effort"]
        sync.state["homework_estimated_home"] = (homework.minutes*home_fraction(profile)+99)//100
        # Keep retained unresolved tasks reserved even when due in the future:
        # an unknown remote write must not permit excessive task counts.
        tombstones = {k for k,r in records.items() if r.get("attempted") and not r.get("uid")
                      and r["exam_day"] < iso}
        retained = {k:r for k,r in records.items()
                    if not r.get("completed_on") and not r.get("dismissed")
                    and phases.get(r["exam"]) != r["phase"] and k not in tombstones}
        reserved = sum(max(r["minutes"],r.get("pending_update",{}).get("minutes",0)) for r in retained.values())
        available = max(0,ceiling-effort-spent-reserved)
        regular = max(0,budget-effort-spent-reserved)
        completed_today = sum(r.get("completed_on")==iso for r in records.values())
        slots = max(0,day.task_cap-len(retained)-max(completed_today,len(spent_sessions)))
        blocked_exams = {r["exam"] for r in retained.values()}
        candidates, needs, selected, feedbacks = [], {}, {}, {}
        assessments, reasons, goals = {}, {}, {}
        relief = sync.state.get("relief_day") == iso
        if any(r.get("pending_update") for r in records.values() if not r.get("completed_on") and not r.get("dismissed")):
            allow_new = False
            phase6_recovery = False
        for exam,p in active:
            context = context_for(exam, level_for(profile, exam))
            # Completed evidence belongs to the child/exam, not the current
            # personal list. Open ownership and writes remain list-scoped.
            all_related, feedback, decision, goal = assess_journal(profile,sync.state,context,today,day.band,day.session_cap)
            goals[exam.key] = goal
            feedbacks[exam.key] = feedback
            assessments[exam.key] = (context, decision)
            reasons[exam.key] = decision.reason
            if exam.key in blocked_exams:
                reasons[exam.key] = "task_cleanup_unconfirmed"
                continue
            relevant = [(k,r) for k,r in records.items() if r["exam"]==exam.key and r["phase"]==p]
            if any(r.get("dismissed") and r["due"]==iso for _,r in relevant):
                reasons[exam.key] = "session_dismissed"
                continue
            pending = [(k,r) for k,r in relevant if not r.get("completed_on") and not r.get("dismissed")]
            if (relief or not allow_new) and goal is not None:
                pending = [(k,r) for k,r in pending if r.get("goal") == goal]
            if pending:
                selected[exam.key] = min(pending,key=lambda pair:(pair[1]["due"],pair[0]))
            minutes = decision.minutes
            if factor < 1:
                minutes = int(minutes*factor)//5*5
                if decision.minutes and not minutes:
                    reasons[exam.key] = "workload_reduced"
            if day.rest:
                minutes = 0
                reasons[exam.key] = "rest_day"
            # Immediate feedback may change or remove pending tasks, but never
            # fill liberated time with replacement work or enlarge other tasks.
            if relief or not allow_new:
                if exam.key not in selected:
                    if minutes:
                        reasons[exam.key] = "feedback_relief" if relief else "planning_deferred"
                    minutes = 0
                else:
                    minutes = min(minutes,selected[exam.key][1]["minutes"])
            if minutes:
                needs[exam.key] = minutes
                candidates.append((exam,p))
        if profile.get("grade_planning",False):
            candidates = prioritize(candidates,sync.state.get("grade_book",new_book()),today)
        if allow_new and not relief:
            candidates = order(candidates, assessments, sync.state, today, selected, profile)
        # One daily phase6 session shares the existing cap. Continuing an
        # already counted session does not occupy a second slot.
        phase6_spent = spent_sessions.get("phase6_daily",0)
        phase6_continuation = int(phase6_spent > 0)
        phase6_cap = max(0,day.session_cap-phase6_spent)
        phase6_slots = slots+phase6_continuation
        phase6_reserved = 0
        if candidates and not relief and not day.rest and slots >= 2-phase6_continuation:
            # Protect a short daily review if an exam session also fits.
            # Only near exams can use flexible minutes above the regular guide.
            exam_room = available if any((e.start.date()-today).days <= 7 for e,_ in candidates) else regular
            review_room = min(5,regular,max(0,exam_room-5))
            provisional = plan_phase6(profile,sync.state,today,review_room,
                                      phase6_slots,phase6_cap,allow_new,spent=phase6_spent,commit=False)
            phase6_reserved = phase6_minutes(provisional)
        exam_slots = slots-int(bool(phase6_reserved) and not phase6_continuation)
        exam_available = max(0,available-phase6_reserved)
        exam_regular = max(0,regular-phase6_reserved)
        allocations = allocate_needs(candidates,exam_available,exam_slots,needs,exam_regular,today,
                                     parallel=allow_new and not relief)
        chosen = {selected[e][0] for e in allocations if e in selected}
        # Remove no-longer-needed owned open work instead of hiding a backlog
        # under tomorrow's date. Never remove completed or foreign items.
        uncertain = len(cleanup_pending - tombstones)
        for key,record in list(sync.scoped_records().items()):
            if record.get("completed_on") or record.get("dismissed") or key in chosen or key in retained or key in tombstones:
                continue
            await sync.delete(key,open_only=True,today=today)
            if key in sync.records:
                uncertain += 1
        if uncertain:
            # A failed cleanup may have consumed the available slots/time.
            # Defer all new writes until the next successful reconciliation.
            allocations = {}
        for exam,p in active:
            minutes = allocations.get(exam.key,0)
            if not minutes:
                continue
            related = [(k,r) for k,r in sync.scoped_records().items() if r["exam"]==exam.key and r["phase"]==p]
            count = sum(bool(r.get("completed_on")) for _,r in related)
            pending = selected.get(exam.key)
            if pending:
                key,r = pending
            else:
                key = task_key(exam,p,today,profile["todo"])
            gap = exam.key in gaps or (bool(pending) and (
                r.get("gap",False) or GAP_HINT in r.get("details", "").splitlines()))
            level = level_for(profile,exam)
            hints = [lesson_hint(exam,lessons,today,tz),LEVEL_HINTS.get(level,"")]
            feedback = feedbacks.get(exam.key)
            if feedback and feedback["answer"] == "help":
                hints.append("Eine vertraute Person um Unterstützung bitten; gemeinsam ein Beispiel klären.")
            elif feedback and feedback["answer"] == "secure":
                hints.append("Nur kurz selbst überprüfen, was noch sicher sitzt; keine zusätzliche Wiederholung erzwingen.")
            elif feedback and feedback["answer"] == "practice":
                hints.append("Gezielt die zuletzt unsicheren Stellen üben, nicht den gesamten Stoff wiederholen.")
            if profile.get("grade_year",0):
                hints.append(f"Nur passende Aufgaben aus dem Stoff der Klassenstufe {profile['grade_year']} verwenden.")
            if minutes >= 20:
                hints.append("Nach der Einheit eine kurze Pause einlegen.")
            fields = task_fields(exam,p,count,minutes,today,gap,"\n".join(h for h in hints if h))
            if feedback and feedback["answer"] == "help":
                fields["title"] = f"Lernen: {exam.study_subject[:75]} – Gemeinsam offene Fragen klären ({minutes} min)"
            elif feedback and feedback["answer"] == "secure":
                fields["title"] = f"Lernen: {exam.study_subject[:75]} – Kurze Kontrollwiederholung ({minutes} min)"
            if assessments[exam.key][1].reason == "limited_preparation":
                fields["title"] = f"Lernen: {exam.study_subject[:75]} – Kurzer Lernstandscheck ({minutes} min)"
                fields["details"] += "\nOhne Unterlagen prüfen, was bereits gelingt; nur die erkannten Lücken notieren oder kurz üben."
            fields["subject"] = exam.study_subject[:80]
            fields["method"] = METHODS[p][count % len(METHODS[p])]
            fields["goal"] = goals[exam.key]
            if fields["goal"]:
                fields["details"] += "\nLernziel: " + fields["goal"] + "\nNur dieses Lernziel bearbeiten; keine zusätzlichen Themen verlangen."
            if p >= 3:
                fields["details"] += "\nZum Abschluss kurz ohne Unterlagen prüfen und Antworten mit den Lernmaterialien vergleichen."
            if feedback and feedback["answer"] == "help":
                fields["method"] = "guided_study"
            elif assessments[exam.key][1].reason == "limited_preparation" or (feedback and feedback["answer"] == "secure"):
                fields["method"] = "retrieval"
            # A cautious preference from comparable archived exams can change
            # the method, never the number or duration of assignments.
            if profile.get("grade_planning") and p in (3,4) and not feedback and assessments[exam.key][1].reason != "limited_preparation":
                preference = preferred_method(sync.state,today,assessments[exam.key][0])
                if preference:
                    instructions = {"retrieval":"Wissen ohne Unterlagen abrufen und danach vergleichen",
                                    "application":"Passende Anwendungsaufgaben aus dem Lernstoff bearbeiten",
                                    "error_correction":"Eigene Fehler erklären und gezielt korrigieren"}
                    fields["method"] = preference
                    fields["title"] = f"Lernen: {exam.study_subject[:75]} – {instructions[preference]} ({minutes} min)"
                    fields["details"] += "\nSchwerpunkt: " + instructions[preference] + ". Keine zusätzliche Lernzeit."
            fields["level"] = level
            fields["scope"] = digest(exam.study_subject,exam.details)
            await sync.upsert(key,fields,today)
        exam_minutes = sum(allocations.values())
        review_room = min(regular,max(0,available-exam_minutes),
                          max(phase6_reserved,regular-exam_minutes))
        phase6_plan = plan_phase6(profile,sync.state,today,
                                 review_room,
                                 0 if day.rest or uncertain else max(0,phase6_slots-len(allocations)),phase6_cap,
                                 (allow_new or phase6_recovery) and not relief,spent=phase6_spent)
        live_exam_ids = {r["exam"] for r in sync.records.values() if not r.get("completed_on")}
        sync.state["missing"] = {k:v for k,v in missing.items() if k in live_exam_ids}
        history = sync.state.setdefault("learning_days",{})
        open_today = any(not r.get("completed_on") and not r.get("dismissed") and r["due"] <= iso
                         for k,r in sync.scoped_records().items() if k not in tombstones)
        history[iso] = bool(spent or allocations or open_today or phase6_plan)
        recent = (today-timedelta(days=14)).isoformat()
        sync.state["learning_days"] = {k:v for k,v in history.items() if k >= recent}
        overload = effort+spent+reserved > ceiling
        overload_days = sync.state.setdefault("overload_days",{})
        if overload:
            overload_days[iso] = True
        else:
            overload_days.pop(iso,None)
        sync.state["overload_days"] = {k:v for k,v in overload_days.items() if k >= recent}
        sync.state["overload"] = overload
        # Report each exam even when no work is assigned. Time is estimated
        # from completed managed records, never inferred from workload feedback.
        preparations = []
        for exam, _ in active:
            context, decision = assessments[exam.key]
            assigned = allocations.get(exam.key, 0)
            reason = reasons[exam.key]
            if exam.key in needs and not assigned:
                remaining = exam_available - sum(allocations.values())
                reason = ("task_cleanup_unconfirmed" if uncertain else
                          "homework_budget_exhausted" if ceiling-effort < 5 and effort else
                          "other_exam_priority" if allocations and exam_slots > 0 and exam_available >= 5
                          and ((exam.start.date()-today).days <= 7 or exam_regular >= 5) else
                          "insufficient_budget" if remaining < 5 else
                          "daily_task_limit" if len(allocations) >= exam_slots else
                          "insufficient_budget")
            reasons[exam.key] = reason
            related = records_for(sync.state,context)
            row = report(context,today,related,feedbacks[exam.key],day.band,
                         day.session_cap,profile.get("rest_day","auto"),decision,reason,assigned)
            row["journal_progress"] = snapshot(sync.state,context,today)
            if reason == "preparation_complete":
                row["next_study_date"] = None
            preparations.append(row)
        confirmed_assignments = {r["exam"] for r in sync.scoped_records().values()
                                 if r.get("uid") and not r.get("dismissed") and not r.get("pending_update")
                                 and r["due"] == iso and r["exam"] in allocations}
        history = record_deferrals(sync.state, assessments, reasons, confirmed_assignments, today,
                                   count=allow_new and not relief and not uncertain and bool(confirmed_assignments))
        for row in preparations:
            row["deferred_days"] = history[row["exam_key"]]
        # Keep future forecasts read-only. Retry an unavailable/estimated
        # outlook at the next ordinary plan, not on every feedback poll.
        previous_preview = sync.state.get('preview',{})
        refresh_preview = (previous_preview.get('date')!=iso
                           or previous_preview.get('school_time_policy')!=SCHOOL_TIME_POLICY
                           or (allow_new and previous_preview.get('status')!='available'))
        if refresh_preview:
            try:
                future_lessons=await self.api.calendar(profile['timetable'],today,tz,7)
                forecast=build_preview(profile,sync.state,today,tz,future_lessons,exams)
                forecast['days'][0]=build_preview(profile,sync.state,today,tz,lessons,exams,days=1)['days'][0]
                sync.state['preview']=forecast
            except Exception:
                # A failed outlook read is not an empty, confirmed timetable.
                # Forecast with explicitly estimated future days; the actual
                # current-day plan was made from a verified calendar response.
                try:
                    estimated=build_preview(profile,sync.state,today,tz,None,exams)
                    estimated['status']='estimated'
                    estimated['days'][0]=build_preview(profile,sync.state,today,tz,lessons,exams,days=1)['days'][0]
                    sync.state['preview']=estimated
                except Exception:
                    sync.state['preview']={'date':iso,'status':'unavailable','days':[],'school_time_policy':SCHOOL_TIME_POLICY}
        elif sync.state['preview'].get('days'):
            try:
                sync.state['preview']['days'][0] = build_preview(
                    profile,sync.state,today,tz,lessons,exams,days=1)['days'][0]
            except Exception:
                # The optional outlook must not invalidate an actual plan.
                pass
        await self.store.save()
        return {"exam_preparation": preparations, "budget_minutes": budget, "planning_ceiling_minutes": ceiling,
                "homework_minutes": effort, "school_minutes": day.school_minutes,
                "timetable_fallback": day.timetable_fallback, "rest_day": day.rest,
                "overload": overload, "unconfirmed_cleanup": uncertain, "workload_factor": factor, "max_daily_sessions": day.task_cap,
                "completed_minutes": spent, "reserved_minutes": reserved,
                "available_minutes": available, "upcoming_exams": len(active),
                "allocated_minutes": sum(allocations.values()),
                "homework_counts": homework.counts,
                "homework_items": [{"title":h.title,"due":h.due.isoformat() if h.due else None,"minutes":h.minutes} for h in homework.items],
                "homework_current_minutes": homework.minutes,
                "homework_inferred_due_count": len(inferred),
                "homework_copy_due_updates": copied_deadlines,
                "phase6_plan": phase6_plan,
                "homework_inferred_due_dates": sorted({d.isoformat() for d in inferred.values()}),
                "homework_deducted": policy.deduct and needs_homework_source(profile),
                "homework_max_age": policy.max_age,
                "homework_include_undated": policy.include_undated,
                "planning_reason": ("task_cleanup_unconfirmed" if uncertain else "allocated" if allocations or phase6_plan else
                    "no_upcoming_exams" if not active else "rest_day" if day.rest else
                    "homework_budget_exhausted" if available < 5 and effort > 0 and ceiling-effort < 5 else
                    "insufficient_budget" if available < 5 else
                    no_session_reason(row["reason"] for row in preparations))}

    async def cleanup_old_targets(self, profile, sync, today=None):
        """Only remove confirmed open owned tasks from an unassigned old target."""
        protected = {p.get(k) for p in self.config["children"] for k in ("todo", "homework", "exams", "timetable")}
        targets = {r["target"] for r in sync.records.values()} - protected
        for target in sorted(targets):
            previous = TaskSync(self.api, self.store, self.entry.entry_id, {**profile, "todo": target})
            try:
                for key, record in list(previous.scoped_records().items()):
                    if not record.get("uid") or record.get("completed_on"):
                        continue
                    item = previous.find(await self.api.todos(target, True), key)
                    if item and item["status"] == "needs_action":
                        await previous.delete(key, open_only=True,today=today)
            except Exception as exc:
                _LOGGER.warning("Old target cleanup deferred (%s)", type(exc).__name__)

    async def open_tasks(self,profile,now,*,with_completion=False):
        today = now.date()
        items = await self.api.todos(profile["todo"])
        sync = TaskSync(self.api,self.store,self.entry.entry_id,profile)
        if with_completion:
            await sync.observe(items,today)
        lines = []
        completed = 0
        for key,record in sync.scoped_records().items():
            item = sync.find(items,key)
            if item and item["status"] == "completed" and record.get("completed_on") == today.isoformat():
                completed += 1
            if record["exam_day"] <= today.isoformat():
                continue
            if item and item["status"] == "needs_action" and str(item.get("due") or record["due"])[:10] <= today.isoformat():
                lines.append(text(item["summary"]))
        source = await self.api.homework(profile) if needs_homework_source(profile) else []
        inferred, cache = await infer_deadlines(self.api,profile,source,today,now.tzinfo,sync.state.get("homework_deadlines",{}))
        homework = assess_homework(profile["provider"],unfinished(profile,sync.state,source),items,today,now.tzinfo,HomeworkPolicy.from_profile(profile), evening=True,inferred=inferred)
        sync.state["homework_deadlines"] = cache
        await self.store.save()
        lines.extend("Hausaufgabe: "+h.title for h in homework.items)
        lines.extend(phase6_lines(profile,sync.state,today))
        return (lines,completed) if with_completion else lines

    def receipt_key(self,date_key,scope,target):
        receipts = self.store.data["sent"].get(date_key,{})
        key = scope+"|"+target
        if key in receipts:
            return key
        prefix = scope+"|"
        return next((k for k in receipts if k.startswith(prefix) and same_target(self.hass,target,k[len(prefix):])),None)

    def has_receipt(self,date_key,scope,target):
        return self.receipt_key(date_key,scope,target) is not None

    async def send_once(self,date_key,scope,target,title,message,*,profile=None,now=None):
        receipts = self.store.data["sent"].setdefault(date_key,{})
        key = scope+"|"+target
        existing = self.receipt_key(date_key,scope,target)
        if existing:
            return receipts[existing] is True
        if not message:
            receipts[key] = True
            await self.store.save()
            return True
        # Claim before remote delivery: an ambiguous timeout must not cause
        # repeated pushes. Record acceptance separately from device delivery.
        receipts[key] = "attempted"
        try:
            await self.store.save()
        except Exception:
            receipts.pop(key,None)
            raise
        try:
            await deliver_notification(self,target,title,message)
        except Exception as exc:
            receipts[key] = "unconfirmed"
            _LOGGER.warning("Notification not confirmed (%s)",type(exc).__name__)
        else:
            receipts[key] = True
        await self.store.save()
        if profile is not None:
            await notification_result(self,profile,now or dt_util.now(),("evening" if scope == profile["id"] else scope.split(":")[0]),
                                      "accepted" if receipts[key] is True else "unconfirmed")
        elif scope in ("parents","exam_parents"):
            await family_notification_result(self,now or dt_util.now(),scope,"accepted" if receipts[key] is True else "unconfirmed")
        return receipts[key] is True

    async def evening(self,now):
        today = now.date().isoformat()
        self.store.data["sent"] = {k:v for k,v in self.store.data["sent"].items() if k >= (now.date()-timedelta(days=7)).isoformat()}
        cfg = settings(self.config)
        if not (cfg["evening_children"] or cfg["evening_parents"]):
            return
        parents = parent_targets(self) if cfg["evening_parents"] else []
        parents_pending = any(not self.has_receipt(today,"parents",t) for t in parents)
        sections = []
        warnings = []
        failures = []
        cutoff = (now.date()-timedelta(days=6)).isoformat()
        for profile in self.config["children"]:
            targets = child_targets(self,profile) if cfg["evening_children"] and profile.get("notify_evening_summary",True) else []
            child_pending = [t for t in targets if not self.has_receipt(today,profile["id"],t)]
            if not (child_pending or parents_pending):
                continue
            state = self.store.data["children"].get(profile["id"],{})
            over_days = {k for k in state.get("overload_days",{}) if k >= cutoff}
            if profile.get("load_feedback"):
                over_days.update(r["day"] for r in state.get("feedback",{}).get("history",[])
                                 if r["kind"] == "load" and r["answer"] == "over" and r["day"] >= cutoff)
            if len(over_days) >= 2:
                warnings.append((state,profile["name"] + ": Wiederholt hohe Lernbelastung. Entlastung und Prioritäten gemeinsam besprechen."))
            try:
                lines,completed = await self.open_tasks(profile,now,with_completion=True)
            except Exception:
                failures.append(profile["name"])
                continue
            body = format_lines(lines, 2800)
            if lines or (cfg["positive_summary"] and completed):
                parent_budget = max(120, 3100 // max(1, len(self.config["children"])) - 100)
                summary = format_lines(lines, parent_budget) if lines else "Keine berücksichtigten Aufgaben mehr offen."
                if completed:
                    summary += f"\nErledigte Lerneinheiten: {completed}"
                sections.append(profile["name"] + ":\n" + summary)
            for target in child_pending:
                title = "📚 Heute noch offen"
                if not lines and cfg["positive_summary"] and completed:
                    title = "📚 Dein Tagesabschluss"
                    body = "Deine berücksichtigten Aufgaben sind erledigt. Zeit für Erholung!"
                await self.send_once(today,profile["id"],target,title,body,profile=profile,now=now)
        if failures and now.time() < time(20,30):
            return  # try again for a complete family summary
        if failures:
            sections.append("Daten nicht verfügbar: "+", ".join(failures))
        for target in parents:
            if self.has_receipt(today,"parents",target):
                continue
            # A late workload response can trigger tomorrow's summary. Send at
            # most one overload reminder per child/parent per seven days.
            pending = [(state,line) for state,line in warnings
                       if state.get("overload_notices",{}).get(target,"") < cutoff]
            message = format_lines([line for _,line in pending]+sections,3500,bullet=False)
            accepted = await self.send_once(today,"parents",target,"📚 Schulischer Tagesabschluss",message,now=now)
            if accepted and pending:
                for state,_ in pending:
                    state.setdefault("overload_notices",{})[target] = today
                await self.store.save()

