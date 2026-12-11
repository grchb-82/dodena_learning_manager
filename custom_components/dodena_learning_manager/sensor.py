"""Per-child budget and optional grade dashboard summaries."""
from datetime import timedelta
from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import dt as dt_util
from .const import DOMAIN, VERSION
from .planning.budget import age_band
from .planning.pedagogy import day_plan
from .models import digest
import json
from .grades.book import new_book, summary

SCAN_INTERVAL = timedelta(minutes=1)


async def async_setup_entry(hass, entry, async_add_entities):
    manager = entry.runtime_data
    async_add_entities([entity for profile in manager.config["children"]
                        for entity in (BudgetSensor(manager, profile), GradeSensor(manager, profile))], True)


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
