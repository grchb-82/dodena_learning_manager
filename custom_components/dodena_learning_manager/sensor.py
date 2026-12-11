"""Per-child budget and optional grade dashboard summaries."""
from datetime import datetime, timedelta
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import dt as dt_util
from .const import DOMAIN, VERSION
from .diagnostics import next_plan
from .planning.budget import age_band
from .planning.pedagogy import day_plan
from .models import digest
import json
from .grades.book import new_book, summary

SCAN_INTERVAL = timedelta(minutes=1)


async def async_setup_entry(hass, entry, async_add_entities):
    manager = entry.runtime_data
    async_add_entities([entity for profile in manager.config["children"]
                        for entity in (BudgetSensor(manager, profile), GradeSensor(manager, profile),
                                       *diagnostic_entities(manager, profile))] + [FamilyNotificationSensor(manager)], True)


class ChildSensor(SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, manager, profile, key):
        self.manager, self.profile = manager, profile
        self._attr_unique_id = f"{manager.entry.entry_id}_{profile['id']}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"{manager.entry.entry_id}_{profile['id']}")},
                                            name=profile["name"], manufacturer="DODENA",
                                            model="Learning Manager", sw_version=VERSION)

    def child_state(self):
        return self.manager.store.data["children"].get(self.profile["id"], {})


class BudgetSensor(ChildSensor):
    _attr_native_unit_of_measurement = "min"
    _attr_icon = "mdi:clock-outline"

    def __init__(self, manager, profile):
        super().__init__(manager, profile, "learning_budget")

    async def async_update(self):
        today = dt_util.now().date()
        state = self.child_state()
        confirmed = (state.get("budget_day") == today.isoformat()
                     and state.get("budget_timetable") == self.profile["timetable"]
                     and state.get("budget_profile") == digest(json.dumps(self.profile,sort_keys=True)))
        fallback = day_plan(self.profile,today,[],dt_util.now().tzinfo,[],state)
        self._attr_native_value = state["budget"] if confirmed else fallback.guide
        self._attr_extra_state_attributes = {
            "age_band": age_band(self.profile.get("birthday"),self.profile.get("age_band","13-15"),today),
            "timetable_confirmed": confirmed and not state.get("timetable_fallback",False),
            "school_minutes": state.get("school_minutes") if confirmed else fallback.school_minutes,
            "planning_ceiling_minutes": state.get("ceiling") if confirmed else fallback.ceiling,
            "overload": state.get("overload",False) if confirmed else False,
            "rest_day": state.get("rest_day",False) if confirmed else fallback.rest,
        }


class GradeSensor(ChildSensor):
    # Grades are personal. Enable explicitly only when HA users may see them.
    _attr_entity_registry_enabled_default = False
    _attr_icon = "mdi:school"

    def __init__(self, manager, profile):
        super().__init__(manager, profile, "grade_average")

    async def async_update(self):
        today = dt_util.now().date()
        book = self.child_state().get("grade_book", new_book())
        report = summary(book, today)
        self._attr_native_value = report.pop("average")
        self._attr_extra_state_attributes = report


TIME_KEYS = {"last_morning_plan":"morning", "last_afternoon_plan":"afternoon",
             "last_manual_plan":"manual", "last_feedback_plan":"feedback"}
MINUTE_KEYS = {"homework_effort":"homework_minutes", "planned_study":"confirmed_minutes",
               "completed_study":"completed_minutes"}
COUNT_KEYS = {"open_study_tasks":"confirmed_open_today", "upcoming_exams":"upcoming_exams"}
ENUM_OPTIONS = {
    "planning_status": ["not_recorded","running","ok","partial","error","interrupted"],
    "planning_reason": ["allocated","no_upcoming_exams","rest_day","homework_budget_exhausted",
                        "insufficient_budget","no_eligible_sessions","task_cleanup_unconfirmed",
                        "task_write_unconfirmed","source_or_planning_failed","exam_source_failed",
                        "timetable_source_failed","personal_todo_source_failed","homework_source_failed"],
    "last_learning_feedback": ["secure","practice","help"],
    "last_workload_feedback": ["under","right","over"],
}


def diagnostic_entities(manager, profile):
    keys = [*TIME_KEYS, "next_plan", "planning_status", "planning_reason", *MINUTE_KEYS,
            *COUNT_KEYS, "last_notification", "last_learning_feedback", "last_workload_feedback"]
    return [PlanningSensor(manager,profile,key) for key in keys]


class PlanningSensor(ChildSensor):
    def __init__(self, manager, profile, key):
        super().__init__(manager,profile,key)
        self.key = key
        if key in TIME_KEYS or key in ("next_plan","last_notification"):
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
            self._attr_icon = "mdi:clock-outline"
        if key in MINUTE_KEYS:
            self._attr_native_unit_of_measurement = "min"
        if key in ENUM_OPTIONS:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = ENUM_OPTIONS[key]
        if key in ("last_learning_feedback","last_workload_feedback"):
            # Sensitive personal feedback; explicit opt-in just like grades.
            self._attr_entity_registry_enabled_default = False

    async def async_update(self):
        state = self.child_state()
        diag = state.get("diagnostics",{})
        now = dt_util.now()
        key = self.key
        self._attr_extra_state_attributes = {}
        if key in TIME_KEYS:
            stamp = diag.get("last",{}).get(TIME_KEYS[key])
            self._attr_native_value = datetime.fromisoformat(stamp) if stamp else None
            self._attr_extra_state_attributes = {"status":diag.get("last_status",{}).get(TIME_KEYS[key])}
        elif key == "next_plan":
            target, estimated = next_plan(state,now)
            self._attr_native_value = target
            self._attr_extra_state_attributes = {"estimated_or_due":estimated}
        elif key == "planning_status":
            value = diag.get("status","not_recorded")
            # A process interrupted by shutdown cannot still be running.
            self._attr_native_value = "interrupted" if value == "running" and not self.manager.lock.locked() else value
            self._attr_extra_state_attributes = {k:diag[k] for k in ("trigger","started","reason") if k in diag}
        elif key == "planning_reason":
            self._attr_native_value = diag.get("reason")
        elif key in MINUTE_KEYS or key in COUNT_KEYS:
            # Never present yesterday's plan as today's result.
            result = diag.get("result",{}) if diag.get("started","")[:10] == now.date().isoformat() else {}
            self._attr_native_value = result.get((MINUTE_KEYS | COUNT_KEYS)[key])
            progress_key = key in ("planned_study","completed_study","open_study_tasks")
            self._attr_extra_state_attributes = {"as_of":diag.get("progress_at" if progress_key else "started"),
                                                "stale":bool(diag.get("progress_stale")) if progress_key else False,
                                                "snapshot":True}
        elif key == "last_notification":
            row = diag.get("notification",{})
            self._attr_native_value = datetime.fromisoformat(row["at"]) if row.get("at") else None
            self._attr_extra_state_attributes = {k:row[k] for k in ("kind","status") if k in row}
        else:
            kind = "session" if key == "last_learning_feedback" else "load"
            rows = [r for r in state.get("feedback",{}).get("history",[]) if r.get("kind") == kind]
            row = max(rows,key=lambda r:r["at"],default={})
            self._attr_native_value = row.get("answer")
            if row:
                self._attr_extra_state_attributes = {"day":row["day"]}


class FamilyNotificationSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "last_family_notification"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self,manager):
        self.manager = manager
        device_id = f"{manager.entry.entry_id}_family"
        self._attr_unique_id = f"{device_id}_last_family_notification"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN,device_id)},name="DODENA Learning Manager",
                                            manufacturer="DODENA",model="Learning Manager",sw_version=VERSION)

    async def async_update(self):
        row = self.manager.store.data.get("family_notification",{})
        self._attr_native_value = datetime.fromisoformat(row["at"]) if row.get("at") else None
        self._attr_extra_state_attributes = {k:row[k] for k in ("kind","status") if k in row}
