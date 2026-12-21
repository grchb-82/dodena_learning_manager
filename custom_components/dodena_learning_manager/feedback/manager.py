"""Actionable Companion notifications, replay protection and immediate replanning."""
import logging
import re
import secrets
from copy import deepcopy
from datetime import time
from homeassistant.util import dt as dt_util
from ..task_sync import TaskSync
from ..diagnostics import run_plan, activity, notification_result, family_notification_result
from ..notifications import parent_targets
from ..providers.signal import notify as deliver_notification, child_settings, uses_app
from .history import data_for, prune, can_ask_load, recipient
from ..providers.companion import feedback_route, response_user
from ..journal.core import sync_records

_LOGGER = logging.getLogger(__name__)
EVENT = "mobile_app_notification_action"
PREFIX = "DODENA_LM_"
ANSWERS = {"session": {"secure": "Kann ich sicher", "practice": "Muss ich noch üben", "help": "Ich brauche Hilfe"},
           "load": {"under": "Zu wenig", "right": "Genau richtig", "over": "Zu viel"}}


class FeedbackManager:
    def __init__(self, manager):
        self.manager = manager

    def route(self, profile):
        others = [p for p in self.manager.config["children"] if p["id"] != profile["id"]]
        return feedback_route(self.manager.hass, profile, others, self.manager.config.get("parents", []))

    def enabled(self, profile, kind):
        return bool(uses_app(child_settings(profile)) and profile.get("feedback_enabled" if kind == "session" else "load_feedback")
                    and self.route(profile))

    async def prune_inactive(self, now):
        active = {p["id"] for p in self.manager.config["children"]}
        changed = False
        for key,state in self.manager.store.data["children"].items():
            if key in active or "feedback" not in state:
                continue
            data = state["feedback"]
            before = deepcopy(data)
            prune(data,now)
            data["pending"] = {}
            changed |= data != before
        if changed:
            await self.manager.store.save()

    async def poll(self, profile, now):
        """Called under the planner lock. Never sends messages for old completions."""
        manager = self.manager
        state = manager.store.data["children"].get(profile["id"])
        if state is None:
            return
        session_enabled = self.enabled(profile, "session")
        load_enabled = self.enabled(profile, "load")
        if "feedback" in state:
            data = state["feedback"]
            before = deepcopy(data)
            prune(data, now)
            data["pending"] = {k:r for k,r in data["pending"].items()
                               if self.enabled(profile, r["kind"]) and self.same_recipient(profile, r)}
            if data != before:
                await manager.store.save()
        if not (session_enabled or load_enabled) or not time(7) <= now.time() < time(20,30):
            return
        data = data_for(state)
        sync = TaskSync(manager.api, manager.store, manager.entry.entry_id, profile)
        items = await manager.api.todos(profile["todo"], True)
        await sync.observe(items, now.date())
        today = now.date().isoformat()
        records = sync.scoped_records()
        completed = [(key,r) for key,r in records.items() if r.get("completed_on") == today]
        # A maximum of two attempts, including failed sends, avoids repeated prompts.
        for key, record in completed:
            if not session_enabled or record.get("feedback_seen") == today:
                continue
            record["feedback_seen"] = today
            await manager.store.save()
            if self.quota(data, today):
                checked = record.get("method") in ("retrieval","application","review","mixed_practice","error_correction")
                question = ("Wie ist die Selbstkontrolle am Ende deiner Übung ausgefallen? Falls du keine gemacht hast, musst du nicht antworten." if checked
                            else "Wie sicher fühlst du dich nach dieser Übung?")
                await self.ask(profile, data, now, "session", {
                    "task": key, "exam": record["exam"], "phase": record["phase"],
                    "completed_on": record["completed_on"], "scope": record.get("scope"),
                    "target_list": profile["todo"], "goal": record.get("goal"),
                    "completion_revision": record.get("completion_revision"), "evidence_type": "self_check" if checked else "confidence",
                }, question + "\n" + record["title"][:180])
        had_work = bool(completed or (state.get("budget_day") == today and max(state.get("effort", 0), state.get("homework_estimated_home",0)) > 0))
        if (load_enabled and time(19) <= now.time() < time(20,30) and had_work
                and self.quota(data, today) and can_ask_load(profile, data, now.date())):
            await self.ask(profile, data, now, "load", {}, "Wie war dein Lernpensum heute? Du kannst ehrlich antworten.")
        return items

    @staticmethod
    def quota(data, today):
        return sum(r["day"] == today for r in data["sent"]) < 2

    def same_recipient(self, profile, request):
        route = self.route(profile)
        return bool(route and request["notify"] == recipient(profile)
                    and request.get("registration") == route.fingerprint
                    and request["user"] == response_user(profile, route))

    async def ask(self, profile, data, now, kind, fields, message):
        if not uses_app(child_settings(profile)):
            return
        route = self.route(profile)
        if route is None:
            return
        token = secrets.token_urlsafe(18)
        request = {**fields, "kind": kind, "notify": recipient(profile),
                   "registration": route.fingerprint, "user": response_user(profile, route),
                   "expires": now.timestamp()+86400}
        data["pending"][token] = request
        data["sent"].append({"day": now.date().isoformat(), "kind": kind})
        # Durable one-shot request, persisted before any remote send.
        await self.manager.store.save()
        labels = ( {"secure":"Alles richtig", "practice":"Noch unsicher", "help":"Ich brauche Hilfe"}
                   if request.get("evidence_type") == "self_check" else ANSWERS[kind])
        actions = [{"action": f"{PREFIX}{token}_{answer}", "title": label}
                   for answer, label in labels.items()]
        try:
            await self.manager.api.notify_actions(recipient(profile), "DODENA MATHEMARCH", message, actions, expected=route)
        except Exception as exc:
            _LOGGER.warning("Feedback notification not confirmed (%s)", type(exc).__name__)
            # Keep the token if delivery succeeded but the response was lost.
            await notification_result(self.manager,profile,now,"feedback_"+kind,"unconfirmed")
        else:
            await notification_result(self.manager,profile,now,"feedback_"+kind,"accepted")

    async def on_event(self, event):
        action = event.data.get("action")
        if not isinstance(action, str):
            return
        match = re.fullmatch(PREFIX + r"([A-Za-z0-9_-]{24})_(secure|practice|help|under|right|over)", action)
        if not match:
            return
        token, answer = match.groups()
        manager = self.manager
        async with manager.lock:
            if manager.stopping:
                return
            now = dt_util.now()
            for profile in manager.config["children"]:
                state = manager.store.data["children"].get(profile["id"], {})
                data = state.get("feedback", {})
                request = data.get("pending", {}).get(token)
                if request is None:
                    continue
                if (request["expires"] <= now.timestamp() or answer not in ANSWERS[request["kind"]]
                        or not self.enabled(profile, request["kind"]) or not self.same_recipient(profile, request)
                        or (request["user"] and request["user"] != getattr(getattr(event, "context", None), "user_id", None))):
                    return
                try:
                    await self.accept(profile, state, data, token, request, answer, now)
                except Exception as exc:
                    _LOGGER.warning("Feedback processing interrupted (%s)", type(exc).__name__)
                return

    async def accept(self, profile, state, data, token, request, answer, now):
        manager = self.manager
        if request["kind"] == "session":
            if request["target_list"] != profile["todo"]:
                return
            sync = TaskSync(manager.api, manager.store, manager.entry.entry_id, profile)
            record = sync.scoped_records().get(request["task"])
            if (not record or record.get("completed_on") != request["completed_on"]
                    or record.get("scope") != request.get("scope")
                    or record.get("goal") != request.get("goal")
                    or record.get("completion_revision") != request.get("completion_revision")):
                return
            item = sync.find(await manager.api.todos(profile["todo"], True), request["task"])
            if not item or item["status"] != "completed":
                return
        row = {k: request[k] for k in ("kind", "task", "exam", "phase", "completed_on", "scope", "evidence_type", "goal", "completion_revision") if k in request}
        row.update(answer=answer, day=now.date().isoformat(), at=now.timestamp())
        previous = deepcopy(data)
        old_journal = deepcopy(state.get("journal"))
        old_relief = state.get("relief_day")
        data["pending"].pop(token)
        data["history"].append(row)
        prune(data, now)
        adaptive = profile.get("feedback_adaptive", True)
        if adaptive and answer in ("secure", "over") and state.get("budget_day") == now.date().isoformat():
            state["relief_day"] = now.date().isoformat()
        sync_records(state,now.date())
        try:
            await manager.store.save()
        except Exception:
            state["feedback"] = previous
            if old_journal is None:
                state.pop("journal",None)
            else:
                state["journal"] = old_journal
            if old_relief is None:
                state.pop("relief_day", None)
            else:
                state["relief_day"] = old_relief
            raise
        await activity(manager,profile,"Lernfeedback empfangen")
        if adaptive:
            # Feedback may reduce or reshape already planned work at any time,
            # but cannot create extra assignments or consume new time today.
            try:
                await run_plan(manager,profile,now,"feedback",allow_new=False)
            except Exception as exc:
                # The answer is stored even if a school source is down; retry
                # through the next normal planning tick rather than asking again.
                state.pop("afternoon", None)
                state.pop("morning", None)
                await manager.store.save()
                _LOGGER.warning("Feedback replanning deferred (%s)", type(exc).__name__)
        if answer == "help" and profile.get("feedback_parent_help"):
            for target in parent_targets(manager):
                try:
                    await deliver_notification(manager, target, "DODENA – Lernhilfe",
                                             profile["name"] + " bittet um Unterstützung bei einer Lerneinheit.")
                except Exception as exc:
                    _LOGGER.warning("Help notification not confirmed (%s)", type(exc).__name__)
                    await family_notification_result(manager,now,"help","unconfirmed")
                else:
                    await family_notification_result(manager,now,"help","accepted")
