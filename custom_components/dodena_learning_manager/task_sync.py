"""Reconcile only tasks owned by this config entry and child.

The ledger is saved before creation. On ambiguous creation results no
blind retry is made before confirmation. Every destructive action re-reads the exact UID and ownership evidence.
"""
from datetime import date, datetime
from copy import deepcopy
from .const import MARKER
from .models import DataError
from .journal.core import sync_records
from .fulfillment import learning_observation, retire_learning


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
        uid = record.get("uid")
        if matches:
            item = matches[0]
            if uid and uid != item["uid"]:
                raise DataError("Managed task UID changed")
            if not uid and not self.payload_matches(item,self.payload(key,record)):
                raise DataError("Unconfirmed creation does not match intended payload")
        elif uid and record.get("clean_payload"):
            item = next((i for i in items if i["uid"] == uid), None)
            if item is None:
                return None
            expected = [record["clean_payload"]]
            if record.get("pending_update"):
                expected.append(self.clean_payload({**record, **record["pending_update"]}))
            if not any(self.payload_matches(item, p) for p in expected):
                raise DataError("Managed task content changed; ownership unconfirmed")
        else:
            return None
        if any(other_key != key and other.get("target") == self.target and other.get("uid") == item["uid"]
               for other_key, other in self.records.items()):
            raise DataError("Managed task UID belongs to multiple records")
        if any(other["summary"] == item["uid"] for other in items if other["uid"] != item["uid"]):
            raise DataError("UID collides with another task title")
        return item

    @staticmethod
    def clean_payload(record):
        return {"item":record["title"],"due_date":record["due"],"description":record["details"]}

    async def hide_marker(self, key, item):
        record = self.records[key]
        if record.get("pending_update") or not self.matches([item], key):
            return
        # Re-read before the write; persist the accepted clean signature before
        # making the remote mutation, including ambiguous timeout recovery.
        item = self.find(await self.api.todos(self.target, True), key)
        if not item or not self.matches([item], key):
            return
        if not item.get("due"):
            return
        clean = {"item":item["summary"], "due_date":str(item["due"])[:10],
                 "description":item["description"].partition("\n")[2]}
        record.update(uid=item["uid"], clean_payload=clean)
        await self.store.save()
        await self.api.change(self.target, item["uid"], {"description":clean["description"]})
        confirmed = self.find(await self.api.todos(self.target, True), key)
        if not confirmed or not self.payload_matches(confirmed, clean):
            raise DataError("Unconfirmed marker removal")

    async def observe(self,items,today):
        changed = False
        for key, record in self.records.items():
            if record["target"] != self.target:
                continue
            previous = dict(record)
            item = self.find(items,key)
            if item:
                record["uid"] = item["uid"]
                proposal = record.get("pending_update")
                if proposal and self.payload_matches(item,self.payload(key,{**record,**proposal})):
                    record.update(proposal)
                    if record.get("clean_payload"):
                        record["clean_payload"] = self.clean_payload(record)
                    record.pop("pending_update",None)
                elif proposal and item["status"] == "completed":
                    # No reliable duration if completion raced a remote edit.
                    record["minutes"] = max(record["minutes"],proposal["minutes"])
                    record.pop("pending_update",None)
                if item["status"] == "completed":
                    claim=self.state.get('task_completion_attempts',{}).get(key)
                    if claim and claim.get('uid')==item['uid']:
                        if claim.get('day')==today.isoformat():
                            record['verified_completion']=True
                            if claim.get('seconds') is not None:
                                record['actual_seconds']=claim['seconds']
                        self.state['task_completion_attempts'].pop(key,None)
                        if self.state.get('study_timer',{}).get('record')==key:
                            self.state.pop('study_timer',None)
                        changed=True
                    if not record.get("completed_on"):
                        # A newly observed completion without a timestamp is
                        # charged today, including a late completion. This
                        # errs on the side of not assigning extra work.
                        value = str(item.get("completed") or "")[:10]
                        try:
                            completed = date.fromisoformat(value)
                        except ValueError:
                            completed = today
                        record["completed_on"] = min(today, completed).isoformat()
                        record["completion_revision"] = record.get("completion_revision",0)+1
                        try:
                            stamp = datetime.fromisoformat(str(item.get("completed") or ""))
                            if stamp.tzinfo and stamp.date() <= today:
                                record["completed_at"] = stamp.isoformat()
                        except ValueError:
                            pass
                else:
                    record.pop("completed_on",None)
                    record.pop("completed_at",None)
                    record.pop("actual_seconds",None)
                    record.pop("verified_completion",None)
                record.pop("dismissed",None)
            elif record.get("uid") and not record.get("completed_on"):
                # A user-deleted item is not blindly recreated.
                record["dismissed"] = True
                record.pop("pending_update",None)
            changed |= previous != record
        changed = sync_records(self.state,today) or changed
        # The fulfillment ledger is source scoped and reconciled with observed tasks.
        previous_ledger = deepcopy(self.state.get('fulfillment'))
        learning_observation(self.profile,self.state,self.records,today)
        changed = changed or previous_ledger != self.state.get('fulfillment')
        if changed:
            await self.store.save()
        # Only legacy/temporarily marked records need the extra remote write.
        for key, record in self.scoped_records().items():
            if record.get("pending_update"):
                continue
            marked = self.matches(items,key)
            if marked and marked[0].get("due"):
                await self.hide_marker(key,marked[0])

    def payload(self,key,record):
        payload = self.clean_payload(record)
        if not record.get("clean_payload"):
            payload["description"] = self.marker(key)+"\n"+record["details"]
        return payload

    @staticmethod
    def payload_matches(item,payload):
        return (item["summary"] == payload["item"] and item.get("description") == payload["description"]
                and str(item.get("due"))[:10] == payload["due_date"])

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
            proposal = record.pop("pending_update",None)
            if proposal:
                record["minutes"] = max(record["minutes"],proposal["minutes"])
            record.update(uid=item["uid"],completed_on=today.isoformat(),
                          completion_revision=record.get("completion_revision",0)+1)
            await self.store.save()
            return
        if item is None and record.get("uid"):
            record["dismissed"] = True
            record.pop("pending_update",None)
            await self.store.save()
            return
        if item is None and record.get("attempted"):
            # Never blindly duplicate a still-unconfirmed remote creation.
            return
        payload = self.payload(key,{**record,**fields})
        if item:
            previous = dict(record)
            record["uid"] = item["uid"]
            wrote = not self.payload_matches(item,payload)
            if wrote:
                record["pending_update"] = dict(fields)
                await self.store.save()
                await self.api.change(self.target,item["uid"],{"rename":payload["item"],
                                      "due_date":payload["due_date"],"description":payload["description"]})
                item = self.find(await self.api.todos(self.target,True),key)
                if not item or not self.payload_matches(item,payload):
                    # Keep the durable proposal for reconciliation. Do not
                    # commit the new duration or continue assigning work.
                    raise DataError("Unconfirmed task update")
            record.update(fields)
            if record.get("clean_payload"):
                record["clean_payload"] = self.clean_payload(record)
            record.pop("pending_update",None)
            if item["status"] == "completed":
                record["completed_on"] = today.isoformat()
                record["completion_revision"] = record.get("completion_revision",0)+1
            if wrote or record != previous:
                await self.store.save()
            if not record.get("pending_update"):
                await self.hide_marker(key,item)
        else:
            record.update(fields)
            record["attempted"] = today.isoformat()
            await self.store.save()
            await self.api.add(self.target,payload)
            confirmed = self.find(await self.api.todos(self.target,True),key)
            if confirmed:
                record["uid"] = confirmed["uid"]
                await self.store.save()
                await self.hide_marker(key,confirmed)

    async def delete(self,key,open_only=False,today=None):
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
        if item and item["status"] == "needs_action":
            retire_learning(self.profile,self.state,key,record,today)
        del self.records[key]
        await self.store.save()

    def scoped_records(self):
        return {key:r for key,r in self.records.items() if r["target"] == self.target}
