"""Only Home Assistant's documented entity actions; no portal credentials."""
import asyncio
from datetime import datetime, time, timedelta
from ..const import REQUIRED_TODO_FEATURES
from ..models import DataError, exam_events, response_rows, validate_todos
from .companion import resolve
from .subjects import homework_subject, is_untaken, is_untaken_exam


class HomeAssistantProvider:
    def __init__(self, hass):
        self.hass = hass

    def state(self, entity):
        state = self.hass.states.get(entity)
        if state is None or state.state in ("unavailable", "unknown"):
            raise DataError("Source or target unavailable")
        return state

    async def call(self, domain, service, data, entity=None, response=False):
        if not self.hass.services.has_service(domain, service):
            raise DataError("Action unavailable")
        kwargs = {"blocking":True, "return_response":response}
        if entity:
            kwargs["target"] = {"entity_id":entity}
        async with asyncio.timeout(30):
            return await self.hass.services.async_call(domain, service, data, **kwargs)

    async def refresh_entity(self, entity):
        # Do not require a valid state before requesting recovery of an unavailable source.
        await self.call("homeassistant", "update_entity", {"entity_id": entity})
        self.state(entity)

    async def calendar(self, entity, today, tz, days):
        self.state(entity)
        start = datetime.combine(today,time.min,tz)
        end = datetime.combine(today+timedelta(days=days),time.min,tz)
        answer = await self.call("calendar","get_events",{"start_date_time":start.isoformat(),"end_date_time":end.isoformat()},entity,True)
        self.state(entity)
        return response_rows(answer,entity,"events")

    async def exams(self, profile, today, tz, days=22):
        """Exams of the subjects that the child attends."""
        rows = await self.calendar(profile["exams"], today, tz, days)
        return [exam for exam in exam_events(rows, profile["exams"], tz, profile["provider"])
                if not is_untaken_exam(profile, exam)]

    async def todos(self, entity, writable=False):
        state = self.state(entity)
        if writable and int(state.attributes.get("supported_features",0)) & REQUIRED_TODO_FEATURES != REQUIRED_TODO_FEATURES:
            raise DataError("Personal list does not support create/update/delete/due date/description")
        answer = await self.call("todo","get_items",{"status":["needs_action","completed"]},entity,True)
        self.state(entity)
        return validate_todos(response_rows(answer,entity,"items"))

    async def homework(self, profile):
        """Homework of the subjects that the child attends."""
        if profile.get("homework_model") == "school":
            return []
        entity = profile["homework"]
        if profile["provider"] == "untis":
            rows = self.state(entity).attributes.get("homeworks")
            if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
                raise DataError("Missing Untis homeworks attribute")
        else:
            rows = await self.todos(entity)
        return [row for row in rows if not is_untaken(profile, homework_subject(profile["provider"], row))]

    async def add(self, target, fields):
        await self.call("todo","add_item",fields,target)

    async def change(self, target, uid, fields):
        await self.call("todo","update_item",{"item":uid,**fields},target)

    async def remove(self, target, uid):
        await self.call("todo","remove_item",{"item":uid},target)

    async def notify(self, target, title, message):
        # Entity target takes precedence, never fall back to a generic notifier.
        if self.hass.states.get(target) is not None:
            state = self.state(target)
            data = {"message": message}
            if int(state.attributes.get("supported_features", 0)) & 1:
                data["title"] = title
            else:
                data["message"] = title + "\n" + message
            await self.call("notify", "send_message", data, target)
        elif target.startswith("notify.mobile_app_"):
            route = resolve(self.hass, target)
            if route is None:
                raise DataError("Notify device unavailable")
            await self.call("notify", route.service,
                            {"target": route.webhook, "title": title, "message": message})
        else:
            raise DataError("Notify entity unavailable")

    async def notify_actions(self, target, title, message, actions, *, expected=None):
        """Send extra notification data using the verified device-action route."""
        route = resolve(self.hass, target)
        if route is None or (expected is not None and route != expected):
            raise DataError("Interactive notify device unavailable or changed")
        await self.call("notify", route.service,
                        {"target": route.webhook, "title": title, "message": message,
                         "data": {"actions": actions}})
