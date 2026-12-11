"""Reconcile only tasks owned by this config entry and child.

The ledger is saved before creation. On ambiguous service results no same-day
blind retry is made. Every destructive action re-reads the exact UID + marker.
"""
from datetime import date
from .const import MARKER
from .models import DataError, digest


class TaskSync:
    def __init__(self, api, store, entry_id, profile):
        self.api, self.store, self.profile = api, store, profile
        self.target = profile["todo"]
        self.state = store.child(profile)
        self.records = self.state["records"]
        self.prefix = f"[{MARKER}:{entry_id}:{profile['id']}:"

    def marker(self,key):
        return self.prefix + key + "]"

    def matches(self,items,key):
        marker = self.marker(key)
        return [i for i in items if (i.get("description") or "").splitlines()[:1] == [marker]]

    def find(self,items,key):
        record = self.records[key]
        matches = self.matches(items,key)
        if len(matches) > 1:
            raise DataError("Ambiguous managed task marker")
        if not matches:
            return None
        item = matches[0]
        if record.get("uid") and record["uid"] != item["uid"]:
            raise DataError("Managed task UID changed")
        if any(other["summary"] == item["uid"] for other in items if other["uid"] != item["uid"]):
            raise DataError("UID collides with another task title")
        return item

    async def observe(self,items,today):
        for key, record in self.records.items():
            if record["target"] != self.target:
                continue
            item = self.find(items,key)
            if item:
                record["uid"] = item["uid"]
                if item["status"] == "completed":
                    if not record.get("completed_on"):
                        # If the provider exposes no completion timestamp, use
                        # the scheduled date (not a later observation date).
                        value = str(item.get("completed") or "")[:10]
                        try:
                            completed = date.fromisoformat(value)
                        except ValueError:
                            completed = min(today, date.fromisoformat(record["due"]))
                        record["completed_on"] = min(today, completed).isoformat()
                else:
                    record.pop("completed_on",None)
                record.pop("dismissed",None)
            elif record.get("uid") and not record.get("completed_on"):
                # A user-deleted item is not blindly recreated.
                record["dismissed"] = True
        await self.store.save()

    def payload(self,key,record):
        return {"item":record["title"],"due_date":record["due"],"description":self.marker(key)+"\n"+record["details"]}

    async def upsert(self,key,fields,today):
        record = self.records.get(key)
        if record and (record["target"] != self.target or record.get("completed_on") or record.get("dismissed")):
            return
        if record is None:
            record = {**fields,"target":self.target}
            self.records[key] = record
        items = await self.api.todos(self.target,True)
        item = self.find(items,key)
        if item and item["status"] == "completed":
            record.update(uid=item["uid"],completed_on=today.isoformat())
            await self.store.save()
            return
        if item is None and record.get("uid"):
            record["dismissed"] = True
            await self.store.save()
            return
        if item is None and record.get("attempted") == today.isoformat():
            return
        record.update(fields)
        payload = self.payload(key,record)
        if item:
            record["uid"] = item["uid"]
            await self.store.save()
            if item["summary"] != payload["item"] or item.get("description") != payload["description"] or str(item.get("due")) != payload["due_date"]:
                await self.api.change(self.target,item["uid"],{"rename":payload.pop("item"),**payload})
        else:
            record["attempted"] = today.isoformat()
            await self.store.save()
            await self.api.add(self.target,payload)
            confirmed = self.find(await self.api.todos(self.target,True),key)
            if confirmed:
                record["uid"] = confirmed["uid"]
                await self.store.save()

    async def delete(self,key,open_only=False):
        record = self.records[key]
        if record["target"] != self.target:
            return
        item = self.find(await self.api.todos(self.target,True),key)
        if item:
            if open_only and item["status"] != "needs_action":
                return
            await self.api.remove(self.target,item["uid"])
            if self.find(await self.api.todos(self.target,True),key):
                return  # remote list hasn't confirmed deletion yet
        # An unconfirmed write can appear later; retain its ledger if no UID.
        elif record.get("attempted") and not record.get("uid"):
            return
        del self.records[key]
        await self.store.save()

    def scoped_records(self):
        return {key:r for key,r in self.records.items() if r["target"] == self.target}
