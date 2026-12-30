"""Admin-only actions; serialize grade edits with planning and persistence."""
from copy import deepcopy
from datetime import date
import re
import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.util import dt as dt_util
from ..const import DOMAIN
from .book import KINDS, new_book, numeric, put_grade, subject_key, summary, match_subject, period
from .scales import for_subject
from ..access import can_manage
from ..models import exam_events

BASE = {vol.Required("child"): str}
FIELDS = {vol.Required("subject"): str, vol.Required("date"): str,
          vol.Required("kind"): vol.In(KINDS), vol.Required("grade"): object,
          vol.Optional("scale"): vol.In(("grade","points")),
          vol.Optional("weight"): object, vol.Optional("note", default=""): str,
          vol.Optional("exam", default=""): str}
SCHEMAS = {
    "add_grade": {**BASE, **FIELDS},
    "update_grade": {**BASE, **FIELDS, vol.Required("grade_id"): str},
    "delete_grade": {**BASE, vol.Required("grade_id"): str},
    "set_target": {**BASE, vol.Required("subject"): str, vol.Required("target"): object},
    "set_weight": {**BASE, vol.Required("subject"): str, vol.Required("kind"): vol.In(KINDS), vol.Required("weight"): object},
    "get_grades": {**BASE, vol.Optional("school_year"): str, vol.Optional("half"): vol.In([1, 2])},
}


async def execute(manager, action, data, *, panel_user=None):
    async with manager.lock:
        if manager.stopping:
            raise ServiceValidationError("Learning Manager is reloading")
        if panel_user is not None and not can_manage(manager,panel_user):
            raise PermissionError("Guardian required")
        matches = [p for p in manager.config["children"] if
                   (data["child"]==p["id"] if panel_user is not None else data["child"] in (p["id"], p["name"]))]
        if len(matches) != 1:
            raise ServiceValidationError("Unknown or ambiguous child")
        state = manager.store.child(matches[0])
        original = state.get("grade_book")
        book = deepcopy(original if original is not None else new_book())
        today = dt_util.now().date()
        try:
            if action == "get_grades":
                year, half = data.get("school_year"), data.get("half")
                if year and (not re.fullmatch(r"\d{4}/\d{4}", year) or int(year[:4])+1 != int(year[5:])):
                    raise ValueError("Invalid school year")
                result = summary(book, today, year, half)
                result["grades"] = [{"id": key, **row} for key, row in book["grades"].items()
                                    if period(date.fromisoformat(row["date"]))[0] == result["school_year"]
                                    and (half is None or period(date.fromisoformat(row["date"]))[1] == half)]
                result["weights"] = book["weights"]
                return result
            result = {}
            if action in ("add_grade", "update_grade"):
                evaluated=for_subject(manager.config,matches[0],data["subject"],data["grade"],data.get("scale","grade"))
                result["grade_id"] = put_grade(book, data, today, data.get("grade_id"),evaluated=evaluated)
                row = book["grades"][result["grade_id"]]
                if action == "add_grade" and row["kind"] == "exam" and not row["exam"]:
                    await match_exam(manager, matches[0], row)
            elif action == "delete_grade":
                del book["grades"][data["grade_id"]]
            elif action == "set_target":
                key = subject_key(data["subject"])
                try:
                    reset = numeric(data["target"], 0, 6) == 0
                except ValueError:
                    reset = False
                if reset:
                    book["targets"].pop(key, None)
                else:
                    book["targets"][key] = for_subject(manager.config,matches[0],key,data["target"])["grade"]
            elif action == "set_weight":
                key = subject_key(data["subject"])
                value = numeric(data["weight"], 0, 100)
                weights = book["weights"].setdefault(key, {})
                if value == 0:
                    weights.pop(data["kind"], None)
                else:
                    weights[data["kind"]] = numeric(value, 0.1, 100)
            else:
                raise ValueError("Unknown action")
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise ServiceValidationError("Invalid grade, subject, date, weight or ID") from None
        state["grade_book"] = book
        try:
            await manager.store.save()
        except Exception:
            if original is None:
                state.pop("grade_book", None)
            else:
                state["grade_book"] = original
            raise ServiceValidationError("Could not save grade book") from None
        return result


async def match_exam(manager, profile, row):
    """Best effort only: unique same-day, same-subject exam, no source writes."""
    try:
        when = date.fromisoformat(row["date"])
        tz = dt_util.now().tzinfo
        exams = exam_events(await manager.api.calendar(profile["exams"], when, tz, 1), profile["exams"], tz, profile.get("provider"))
        matches = [exam for exam in exams if exam.start.date() == when
                   and match_subject(exam.study_subject, [row["subject"]]) == row["subject"]]
        if len(matches) == 1:
            row["exam"] = matches[0].title[:240]
    except Exception:
        # A missing historical calendar must never prevent manual grade entry.
        pass


def register(hass, manager):
    def handler_for(action):
        async def handler(call):
            result = await execute(manager, action, call.data)
            return result if call.return_response else None
        return handler
    for action, schema in SCHEMAS.items():
        async_register_admin_service(hass, DOMAIN, action, handler_for(action),
                                     vol.Schema(schema), SupportsResponse.ONLY if action == "get_grades" else SupportsResponse.OPTIONAL)


def unregister(hass):
    for action in SCHEMAS:
        hass.services.async_remove(DOMAIN, action)
