"""Manual planning controls on child devices and a family device."""
from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN, VERSION


async def async_setup_entry(hass, entry, async_add_entities):
    manager = entry.runtime_data
    async_add_entities([PlanButton(manager),
                        *(PlanButton(manager, profile) for profile in manager.config["children"])])


class PlanButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "plan_now"
    _attr_icon = "mdi:calendar-sync"

    def __init__(self, manager, profile=None):
        self.manager = manager
        self.profile = profile
        scope = profile["id"] if profile else "family"
        name = profile["name"] if profile else "DODENA Learning Manager"
        device_id = f"{manager.entry.entry_id}_{scope}"
        self._attr_unique_id = f"{device_id}_plan_now"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device_id)}, name=name,
                                            manufacturer="DODENA", model="Learning Manager", sw_version=VERSION)

    @property
    def available(self):
        return not self.manager.stopping

    async def async_press(self):
        # Preserve the caller's context so the admin service also protects buttons.
        if self.manager.stopping or self._context is None:
            raise ServiceValidationError("Learning Manager unavailable or missing caller context")
        data = {"child": self.profile["id"]} if self.profile else {}
        await self.hass.services.async_call(DOMAIN, "plan_now", data, blocking=True,
                                            context=self._context)
