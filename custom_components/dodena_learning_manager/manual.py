"""Manual planning and read-only source refresh, serialized with scheduled work."""
import logging

import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .models import exam_events, SourceError, source_stage
from .planning.budget import school_day
from .planning.pedagogy import needs_homework_source
from .planning.daily import active_exams
from .providers.homework import HomeworkPolicy, assess_homework
from .task_sync import TaskSync

_LOGGER = logging.getLogger(__name__)
ACTIONS = ("plan_now", "refresh_sources")


def select_profiles(manager, child):
    """An omitted child means all; an invalid selector never means all."""
    profiles = manager.config["children"]
    if child is None:
        return list(profiles)
    matches = [p for p in profiles if child in (p["id"], p["name"])]
    if len(matches) != 1:
        raise ServiceValidationError("Unknown or ambiguous child")
    return matches


async def refresh(manager, profile, now):
    """Ask HA to refresh only the configured school sources, then read them."""
    for key, reason in (("timetable", "timetable_source_failed"), ("exams", "exam_source_failed"),
                        ("homework", "homework_source_failed")):
        if key == "homework" and not needs_homework_source(profile):
            continue
        with source_stage(reason):
            await manager.api.refresh_entity(profile[key])
    with source_stage("timetable_source_failed"):
        lessons = await manager.api.calendar(profile["timetable"], now.date(), now.tzinfo, 2)
        school_day(lessons, now.date(), now.tzinfo)
    with source_stage("exam_source_failed"):
        exams = exam_events(await manager.api.calendar(profile["exams"], now.date(), now.tzinfo, 22),
                            profile["exams"], now.tzinfo, profile["provider"])
    with source_stage("homework_source_failed"):
        homework = await manager.api.homework(profile) if needs_homework_source(profile) else []
        # Validate source rows without touching the personal To-do list or ledger.
        assessment = assess_homework(profile["provider"], homework, [], now.date(), now.tzinfo,
                                     HomeworkPolicy.from_profile(profile))
    return {"lesson_events": len(lessons), "upcoming_exams": len(active_exams(exams, now.date())),
            "homework_records": len(homework), "homework_source_counts": assessment.counts}


async def plan_now(manager, profile, now, reset_homework=False):
    """Run the normal planner, without consuming scheduled planning slots."""
    with source_stage("timetable_source_failed"):
        lessons = await manager.api.calendar(profile["timetable"], now.date(), now.tzinfo, 2)
        long_day, _ = school_day(lessons, now.date(), now.tzinfo)
    result = await manager.plan(profile, now, lessons, long_day, reset_homework=reset_homework)
    # Report actual confirmed items, not merely requested writes.
    sync = TaskSync(manager.api, manager.store, manager.entry.entry_id, profile)
    items = await manager.api.todos(profile["todo"], True)
    confirmed = 0
    pending = 0
    for key, record in sync.scoped_records().items():
        if record.get("completed_on") or record.get("dismissed"):
            continue
        item = sync.find(items, key)
        if item and item["status"] == "needs_action":
            if str(item.get("due") or record["due"])[:10] <= now.date().isoformat():
                confirmed += 1
        elif not item and record.get("attempted") and not record.get("uid") and record["due"] <= now.date().isoformat() and record["exam_day"] >= now.date().isoformat():
            pending += 1
    if pending and not confirmed:
        result["planning_reason"] = "task_write_unconfirmed"
    return {**result, "confirmed_open_today": confirmed, "unconfirmed_writes": pending}


async def execute(manager, action, child=None, reset_homework=False):
    if action not in ACTIONS:
        raise ServiceValidationError("Unknown manual action")
    if type(reset_homework) is not bool or (reset_homework and action != "plan_now"):
        raise ServiceValidationError("Invalid homework reset option")
    async with manager.lock:
        if manager.stopping:
            raise ServiceValidationError("Learning Manager is reloading")
        profiles = select_profiles(manager, child)
        results = []
        operation = plan_now if action == "plan_now" else refresh
        for profile in profiles:
            if manager.stopping:
                raise ServiceValidationError("Learning Manager is reloading")
            try:
                now = dt_util.now()
                if action == "plan_now":
                    result = await operation(manager, profile, now, reset_homework=reset_homework)
                else:
                    result = await operation(manager, profile, now)
            except Exception as exc:
                # No school content or raw upstream exceptions in logs or responses.
                _LOGGER.warning("Manual %s failed for profile %s (%s)", action,
                                profile["id"][:8], type(exc).__name__)
                results.append({"child": profile["id"], "status": "error",
                                "reason": str(exc) if isinstance(exc, SourceError) else "source_or_planning_failed"})
            else:
                results.append({"child": profile["id"], "status": "ok", **result})
        return {"children": results}


def register(hass, manager):
    def handler_for(action):
        async def handler(call):
            result = await execute(manager, action, call.data.get("child"), call.data.get("reset_homework", False))
            if call.return_response:
                return result
            if any(row["status"] == "error" for row in result["children"]):
                raise ServiceValidationError("Manual operation failed for one or more children; check the log or request response data")
            if any(row.get("unconfirmed_writes", 0) or row.get("unconfirmed_cleanup", 0) for row in result["children"]):
                raise ServiceValidationError("One or more task changes are not yet confirmed; check the To-do list")
            return None
        return handler

    for action in ACTIONS:
        schema = {vol.Optional("child"): str}
        if action == "plan_now":
            schema[vol.Optional("reset_homework", default=False)] = bool
        async_register_admin_service(hass, DOMAIN, action, handler_for(action),
                                     vol.Schema(schema),
                                     SupportsResponse.OPTIONAL)


def unregister(hass):
    for action in ACTIONS:
        hass.services.async_remove(DOMAIN, action)
