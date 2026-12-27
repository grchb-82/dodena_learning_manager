"""Persist actual planning outcomes and expose non-content operational diagnostics."""
import asyncio
from datetime import datetime, time, timedelta
import logging

from .const import DOMAIN
from .models import SourceError, source_stage
from .planning.budget import age_band, school_day, school_periods
from .task_sync import TaskSync
from .planning.pedagogy import LIMITS
from .planning.preparation import decide, report
from .feedback.history import latest_for
from .journal.core import snapshot, reconcile_manual_effort, records_for, managed_effort
from .fulfillment import cover
from .journal.planning import assess as assess_journal
from .providers.phase6 import reconcile_effort as reconcile_phase6_effort, current_state as phase6_state, binding as phase6_binding

_LOGGER = logging.getLogger(__name__)


def afternoon_time(profile, now, lessons):
    today = now.date()
    _, end = school_day(lessons,today,now.tzinfo)
    if profile.get("school_model") == "full" and today.weekday() < 5:
        periods = school_periods(lessons,today,now.tzinfo)
        start = min((s for s,_ in periods), default=datetime.combine(today,time(8),now.tzinfo))
        end = max(end or start, start + timedelta(minutes=int(profile.get("fallback_school_minutes",0)) or 480))
    ready = end + timedelta(minutes=30) if end else datetime.combine(today,time(15,30),now.tzinfo)
    return max(ready, datetime.combine(today,time(11),now.tzinfo))


def next_plan(state, now):
    today = now.date().isoformat()
    morning = datetime.combine(now.date(),time(6,30),now.tzinfo)
    close = datetime.combine(now.date(),time(18,30),now.tzinfo)
    if now < close and state.get("morning") != today:
        return morning, now >= morning
    if now < close and state.get("afternoon") != today:
        value = state.get("next_afternoon")
        confirmed = bool(value and value[:10] == today)
        target = datetime.fromisoformat(value) if confirmed else datetime.combine(now.date(),time(15,30),now.tzinfo)
        if target < close:
            return target, not confirmed or now >= target
    return datetime.combine(now.date()+timedelta(days=1),time(6,30),now.tzinfo), False


async def activity(manager, profile, message, *, key="planning_status"):
    """Best-effort HA activity, linked to the child's status sensor if registered."""
    try:
        hass = manager.hass
        if not hass or not hass.services.has_service("logbook","log"):
            return
        from homeassistant.helpers import entity_registry
        entity_id = entity_registry.async_get(hass).async_get_entity_id(
            "sensor", DOMAIN, f"{manager.entry.entry_id}_{profile['id']}_{key}")
        if not entity_id:
            return  # Respect disabled/missing diagnostic entity.
        async with asyncio.timeout(5):
            await hass.services.async_call("logbook","log",{"name":"DODENA MATHEMARCH",
                                            "message":message,"entity_id":entity_id},blocking=True)
    except Exception as exc:
        _LOGGER.debug("Activity unavailable (%s)",type(exc).__name__)


async def confirmed_counts(manager, profile, now, items=None):
    sync = TaskSync(manager.api,manager.store,manager.entry.entry_id,profile)
    if items is None:
        items = await manager.api.todos(profile["todo"],True)
    count = minutes = pending = 0
    by_exam, unconfirmed = {}, set()
    today = now.date().isoformat()
    for key, record in sync.scoped_records().items():
        if record.get("completed_on") or record.get("dismissed"):
            continue
        item = sync.find(items,key)
        if item and item["status"] == "needs_action" and str(item.get("due") or record["due"])[:10] <= today:
            count += 1
            minutes += record["minutes"]
            by_exam[record["exam"]] = by_exam.get(record["exam"], 0) + record["minutes"]
        elif not item and record.get("attempted") and not record.get("uid") and record["due"] <= today and record["exam_day"] >= today:
            pending += 1
            unconfirmed.add(record["exam"])
    return {"confirmed_open_today":count,"confirmed_minutes":minutes,"unconfirmed_writes":pending}, by_exam, unconfirmed


def preparation_snapshot(profile, state, today, previous, by_exam, unconfirmed):
    """Refresh evidence from observed records, never schedule work here.

    Keep a blocked plan's reason if the underlying evidence has not changed.
    Dates are estimates, not reservations. Confirmed open work is due today.
    """
    band = age_band(profile.get("birthday"),profile.get("age_band","13-15"),today)
    cap = LIMITS[band][1]
    result = []
    for old in previous:
        context = {k:old[k] for k in ("exam_key","scope","subject","exam_date","assessment","level","source_topics","title") if k in old}
        key = context["exam_key"]
        related, feedback, decision, _ = assess_journal(profile,state,context,today,band,cap)
        confirmed = by_exam.get(key,0)
        reason = old["reason"]
        if key in unconfirmed:
            reason = "task_write_unconfirmed"
        elif reason == "task_cleanup_unconfirmed":
            pass  # A read-only poll cannot finish the cleanup transaction.
        elif confirmed:
            if reason == "task_write_unconfirmed":
                reason = decision.reason
        elif reason in ("rest_day","homework_budget_exhausted","insufficient_budget",
                        "daily_task_limit","feedback_relief","session_dismissed",
                        "workload_reduced","planning_deferred","other_exam_priority"):
            pass  # Retain actual plan constraints; polling does not reconsider them.
        elif not decision.minutes:
            reason = decision.reason
        else:
            reason = "awaiting_replan"
        row = report(context,today,records_for(state,context),feedback,band,cap,profile.get("rest_day","auto"),
                     decision,reason,confirmed)
        row["journal_progress"] = snapshot(state,context,today)
        if decision.reason == "preparation_complete":
            row["next_study_date"] = None
        row["deferred_days"] = old.get("deferred_days",[])
        row["allocated_minutes"] = old["allocated_minutes"]
        row["confirmed_open_minutes"] = confirmed
        result.append(row)
    return result


async def run_plan(manager, profile, now, trigger, lessons=None, long_day=None, **kwargs):
    """Record attempts, source errors and confirmed results for all plan entry points."""
    state = manager.store.child(profile)
    diag = state.setdefault("diagnostics",{})
    stamp = now.isoformat()
    diag["status"] = "running"
    diag["trigger"] = trigger
    diag["started"] = stamp
    diag.setdefault("last",{})[trigger] = stamp
    diag.setdefault("last_status",{})[trigger] = "running"
    diag.pop("reason",None)
    diag.pop("result",None)
    await manager.store.save()
    await activity(manager,profile,"Lernplanung gestartet: " + trigger)
    try:
        if lessons is None:
            with source_stage("timetable_source_failed"):
                lessons = await manager.api.calendar(profile["timetable"],now.date(),now.tzinfo,2)
                long_day,_ = school_day(lessons,now.date(),now.tzinfo)
        result = await manager.plan(profile,now,lessons,long_day,**kwargs)
        with source_stage("personal_todo_source_failed"):
            items = await manager.api.todos(profile["todo"],True)
            sync = TaskSync(manager.api,manager.store,manager.entry.entry_id,profile)
            await sync.observe(items,now.date())
            counts, by_exam, unconfirmed = await confirmed_counts(manager,profile,now,items)
            result.update(counts)
            if state.get("spent_day") == now.date().isoformat():
                spent = state.setdefault("spent_sessions", {})
                spent.update({k:managed_effort(r) for k,r in sync.records.items()
                              if r.get("completed_on") == now.date().isoformat()})
                reconcile_manual_effort(spent, state, now.date())
                reconcile_phase6_effort(spent, state, now.date())
                result["completed_minutes"] = sum(spent.values())
            if "exam_preparation" in result:
                result["exam_preparation"] = preparation_snapshot(
                    profile,state,now.date(),result["exam_preparation"],by_exam,unconfirmed)
        if result["unconfirmed_writes"] and not result.get("unconfirmed_cleanup"):
            result["planning_reason"] = "task_write_unconfirmed"
        partial = bool(result.get("unconfirmed_writes") or result.get("unconfirmed_cleanup"))
    except Exception as exc:
        diag.update(status="error",reason=str(exc) if isinstance(exc,SourceError) else "source_or_planning_failed")
        diag["last_status"][trigger] = "error"
        await manager.store.save()
        await activity(manager,profile,"Lernplanung fehlgeschlagen: " + diag["reason"])
        raise
    diag.update(status="partial" if partial else "ok",reason=result["planning_reason"],result=dict(result),
                progress_at=stamp,progress_stale=False)
    diag["last_status"][trigger] = diag["status"]
    if not partial:
        cover(profile,state,now.date(),"plan")
    else:
        state.get("fulfillment",{}).get("coverage",{}).get(now.date().isoformat(),{}).pop("plan",None)
    await manager.store.save()
    await activity(manager,profile,"Lernplanung abgeschlossen: " + diag["status"] + " / " + diag["reason"])
    return result


async def notification_result(manager, profile, now, kind, status):
    state = manager.store.child(profile)
    state.setdefault("diagnostics",{})["notification"] = {"at":now.isoformat(),"kind":kind,"status":status}
    await manager.store.save()
    await activity(manager,profile,"Benachrichtigung: " + kind + " / " + status)


async def family_notification_result(manager, now, kind, status):
    manager.store.data["family_notification"] = {"at":now.isoformat(),"kind":kind,"status":status}
    await manager.store.save()
    await activity(manager,{"id":"family"},"Elternbenachrichtigung: " + kind + " / " + status,
                   key="last_family_notification")


async def refresh_progress(manager,profile,now,items=None):
    """Update confirmed progress on normal polling without allocating new work."""
    state = manager.store.data["children"].get(profile["id"],{})
    diag = state.get("diagnostics",{})
    result = diag.get("result")
    today = now.date().isoformat()
    if result is None or diag.get("started","")[:10] != today:
        if not state.get("records"):
            return
        sync = TaskSync(manager.api,manager.store,manager.entry.entry_id,profile)
        await sync.observe(items if items is not None else await manager.api.todos(profile["todo"],True),now.date())
        return
    try:
        if items is None:
            items = await manager.api.todos(profile["todo"],True)
        sync = TaskSync(manager.api,manager.store,manager.entry.entry_id,profile)
        await sync.observe(items,now.date())
        counts, by_exam, unconfirmed = await confirmed_counts(manager,profile,now,items)
        if "exam_preparation" in result:
            counts["exam_preparation"] = preparation_snapshot(
                profile,state,now.date(),result["exam_preparation"],by_exam,unconfirmed)
        spent = dict(state.get("spent_sessions",{})) if state.get("spent_day") == today else {}
        spent.update({k:managed_effort(r) for k,r in sync.records.items() if r.get("completed_on") == today})
        reconcile_manual_effort(spent, state, now.date())
        reconcile_phase6_effort(spent, state, now.date())
        counts["completed_minutes"] = sum(spent.values())
        if phase6_binding(profile) or "phase6_plan" in result:
            counts["phase6_plan"] = [dict(row) for row in phase6_state(profile,state,now.date()).get("plan",[])]
        spent_changed = state.get("spent_day") == today and state.get("spent_sessions",{}) != spent
        if spent_changed:
            state["spent_sessions"] = spent
    except Exception:
        if not diag.get("progress_stale"):
            diag["progress_stale"] = True
            await manager.store.save()
        return
    if spent_changed or diag.get("progress_stale") or any(result.get(k) != v for k,v in counts.items()):
        result.update(counts)
        diag.update(progress_at=now.isoformat(),progress_stale=False)
        await manager.store.save()
