"""Durable, local state for task ownership and notification receipts."""
from homeassistant.helpers.storage import Store
from .const import DOMAIN
from .models import DataError


class LearningStore:
    def __init__(self,hass,entry_id):
        self.store = Store(hass,1,f"{DOMAIN}.{entry_id}", private=True)
        self.data = {"children":{},"sent":{}}

    async def load(self):
        value = await self.store.async_load()
        if value is not None:
            if not isinstance(value,dict) or not isinstance(value.get("children"),dict) or not isinstance(value.get("sent"),dict):
                raise DataError("Invalid persisted data")
            self.data = value

    async def save(self):
        await self.store.async_save(self.data)

    def child(self,profile):
        return self.data["children"].setdefault(profile["id"],{"records":{},"missing":{}})
