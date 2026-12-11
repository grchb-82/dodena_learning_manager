"""Manual planning and read-only source refresh, serialized with scheduled work."""
import logging

import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .models import exam_events
from .planning.budget import school_day
from .planning.daily import active_exams
from .providers.homework import select_homework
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
    for entity in dict.fromkeys(profile[k] for k in ("timetable", "exams", "homework")):
        await manager.api.refresh_entity(entity)
    lessons = await manager.api.calendar(profile["timetable"], now.date(), now.tzinfo, 2)
    school_day(lessons, now.date(), now.tzinfo)
    exams = exam_events(await manager.api.calendar(profile["exams"], now.date(), now.tzinfo, 22),
                        profile["exams"], now.tzinfo)
    homework = await manager.api.homework(profile)
    # Validate source rows without touching the personal To-do list or ledger.
    select_homework(profile["provider"], homework, [], now.date(), now.tzinfo,
                    profile.get("include_backlog", False))
    return {"lesson_events": len(lessons), "upcoming_exams": len(active_exams(exams, now.date())),
            "homework_records": len(homework)}


async def plan_now(manager, profile, now):
    """Run the normal planner, without consuming scheduled planning slots."""
    lessons = await manager.api.calendar(profile["timetable"], now.date(), now.tzinfo, 2)
    long_day, _ = school_day(lessons, now.date(), now.tzinfo)
    result = await manager.plan(profile, now, lessons, long_day)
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
        elif not item and record.get("attempted") and not record.get("uid") and record["due"] <= now.date().isoformat():
            pending += 1
    return {**result, "confirmed_open_today": confirmed, "unconfirmed_writes": pending}


async def execute(manager, action, child=None):
    if action not in ACTIONS:
        raise ServiceValidationError("Unknown manual action")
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
                result = await operation(manager, profile, dt_util.now())
            except Exception as exc:
                # No school content or raw upstream exceptions in logs or responses.
                _LOGGER.warning("Manual %s failed for profile %s (%s)", action,
                                profile["id"][:8], type(exc).__name__)
                results.append({"child": profile["id"], "status": "error",
                                "reason": "source_or_planning_failed"})
            else:
                results.append({"child": profile["id"], "status": "ok", **result})
        return {"children": results}


def register(hass, manager):
    def handler_for(action):
        async def handler(call):
            result = await execute(manager, action, call.data.get("child"))
            if call.return_response:
                return result
            if any(row["status"] == "error" for row in result["children"]):
                raise ServiceValidationError("Manual operation failed for one or more children; check the log or request response data")
            if any(row.get("unconfirmed_writes", 0) for row in result["children"]):
                raise ServiceValidationError("One or more task writes are not yet confirmed; check the To-do list")
            return None
        return handler

    for action in ACTIONS:
        async_register_admin_service(hass, DOMAIN, action, handler_for(action),
                                     vol.Schema({vol.Optional("child"): str}),
                                     SupportsResponse.OPTIONAL)


def unregister(hass):
    for action in ACTIONS:
        hass.services.async_remove(DOMAIN, action)
