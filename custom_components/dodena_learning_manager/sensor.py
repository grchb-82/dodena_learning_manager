"""Per-child budget and optional grade dashboard summaries."""
from datetime import date, datetime, timedelta
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import dt as dt_util
from .const import DOMAIN, VERSION
from .diagnostics import next_plan
from .planning.budget import age_band
from .planning.pedagogy import day_plan, SCHOOL_TIME_POLICY
from .models import digest
import json
from .grades.book import new_book, summary
from .journal.core import totals
from .fulfillment import weekly as fulfillment_week, options
from .providers.phase6 import binding as phase6_binding, current_state as phase6_state, vocabulary as phase6_vocabulary

SCAN_INTERVAL = timedelta(minutes=1)


async def async_setup_entry(hass, entry, async_add_entities):
    manager = entry.runtime_data
    async_add_entities([entity for profile in manager.config["children"]
                        for entity in (BudgetSensor(manager, profile), GradeSensor(manager, profile),
                                       *diagnostic_entities(manager, profile), *journal_entities(manager,profile), *phase6_entities(manager,profile))] + [FamilyNotificationSensor(manager)], True)


class ChildSensor(SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, manager, profile, key):
        self.manager, self.profile = manager, profile
        self._attr_unique_id = f"{manager.entry.entry_id}_{profile['id']}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"{manager.entry.entry_id}_{profile['id']}")},
                                            name=profile["name"], manufacturer="DODENA",
                                            model="MATHEMARCH", sw_version=VERSION)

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
        diag=state.get("diagnostics",{})
        source_failed=(diag.get("started","")[:10]==today.isoformat()
                       and diag.get("status")=="error" and diag.get("reason")=="timetable_source_failed")
        confirmed = (not source_failed and state.get("budget_day") == today.isoformat()
                     and state.get("budget_school_time_policy")==SCHOOL_TIME_POLICY
                     and state.get("budget_timetable") == self.profile["timetable"]
                     and state.get("budget_profile") == digest(json.dumps(self.profile,sort_keys=True)))
        fallback = day_plan(self.profile,today,None,dt_util.now().tzinfo,[],state)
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
                        "timetable_source_failed","personal_todo_source_failed","homework_source_failed",
                        "review_interval","mastery_feedback","daily_need_met","feedback_relief",
                        "session_dismissed","daily_task_limit","workload_reduced","planning_deferred",
                        "limited_preparation","scheduled_review","awaiting_replan","preparation_complete","other_exam_priority"],
    "current_learning_phase": ["orientation","development","practice","consolidation","final_review","multiple","no_exams"],
    "preparation_status": ["limited_preparation","preparation_recorded","secure_feedback","practice_needed","help_needed","multiple","no_exams"],
    "knowledge_status": ["unknown","secure","practice","help","multiple","no_exams"],
    "last_learning_feedback": ["secure","practice","help"],
    "last_workload_feedback": ["under","right","over"],
}


PREPARATION_KEYS = ("exam_preparation_minutes", "exam_preparation_sessions", "current_learning_phase",
                    "next_study_session", "preparation_status", "knowledge_status")
PHASE_CODES = {1:"orientation",2:"development",3:"practice",4:"consolidation",5:"final_review"}


def diagnostic_entities(manager, profile):
    keys = [*TIME_KEYS, "next_plan", "planning_status", "planning_reason", *MINUTE_KEYS,
            *COUNT_KEYS, *PREPARATION_KEYS, "last_notification", "last_learning_feedback", "last_workload_feedback"]
    return [PlanningSensor(manager,profile,key) for key in keys]


class PlanningSensor(ChildSensor):
    def __init__(self, manager, profile, key):
        super().__init__(manager,profile,key)
        self.key = key
        if key in TIME_KEYS or key in ("next_plan","last_notification"):
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
            self._attr_icon = "mdi:clock-outline"
        if key == "next_study_session":
            self._attr_device_class = SensorDeviceClass.DATE
            self._attr_icon = "mdi:calendar-clock"
        if key in MINUTE_KEYS or key == "exam_preparation_minutes":
            self._attr_native_unit_of_measurement = "min"
        if key in ENUM_OPTIONS:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = ENUM_OPTIONS[key]
        if key in ("last_learning_feedback","last_workload_feedback","knowledge_status","preparation_status"):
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
            if diag.get("started", "")[:10] == now.date().isoformat():
                rows = diag.get("result",{}).get("exam_preparation")
                if rows is not None:
                    self._attr_extra_state_attributes = {"exams": [
                        {k:r.get(k) for k in ("subject","exam_date","reason","confirmed_open_minutes","deferred_days")}
                        for r in rows], "as_of":diag.get("progress_at"), "stale":bool(diag.get("progress_stale"))}
        elif key in MINUTE_KEYS or key in COUNT_KEYS:
            # Never present yesterday's plan as today's result.
            result = diag.get("result",{}) if diag.get("started","")[:10] == now.date().isoformat() else {}
            self._attr_native_value = result.get((MINUTE_KEYS | COUNT_KEYS)[key])
            progress_key = key in ("planned_study","completed_study","open_study_tasks")
            self._attr_extra_state_attributes = {"as_of":diag.get("progress_at" if progress_key else "started"),
                                                "stale":bool(diag.get("progress_stale")) if progress_key else False,
                                                "snapshot":True}
            if key == "planned_study":
                # phase6 cards belong to today's work, but are not part of the confirmed preparation minutes.
                self._attr_extra_state_attributes.update(phase6_vocabulary(self.profile,state,now.date()) or {})
            if key == "homework_effort":
                self._attr_extra_state_attributes.update(inferred_due_count=result.get("homework_inferred_due_count"),
                                                        inferred_due_dates=result.get("homework_inferred_due_dates", []),
                                                        copy_due_updates=result.get("homework_copy_due_updates"),
                                                        deadline_sync=state.get("homework_due_diagnostics",{}))
        elif key in PREPARATION_KEYS:
            self.update_preparation(diag,now,key)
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


    def update_preparation(self, diag, now, key):
        rows = (diag.get("result",{}).get("exam_preparation")
                if diag.get("started", "")[:10] == now.date().isoformat() else None)
        self._attr_native_value = None
        self._attr_extra_state_attributes = {"as_of":diag.get("progress_at"),
            "stale":bool(diag.get("progress_stale")), "snapshot":True}
        if rows is None:
            return
        if key in ("exam_preparation_minutes","exam_preparation_sessions"):
            field = "completed_minutes" if key.endswith("minutes") else "completed_sessions"
            self._attr_native_value = sum(r[field] for r in rows)
            if key.endswith("minutes"):
                self._attr_extra_state_attributes["exams"] = [
                    {k:r[k] for k in ("subject","exam_date","completed_minutes","completed_sessions",
                                      "completed_days","completed_phases","last_completed","phase")}
                    for r in rows]
        elif key == "next_study_session":
            dates = [date.fromisoformat(r["next_study_date"]) for r in rows if r.get("next_study_date")]
            self._attr_native_value = min(dates,default=None)
            self._attr_extra_state_attributes["estimated"] = True
            self._attr_extra_state_attributes["exams"] = [
                {k:r.get(k) for k in ("subject","exam_date","next_study_date","confirmed_open_minutes")}
                for r in rows]
        else:
            values = [PHASE_CODES.get(r["phase"]) if key == "current_learning_phase" else r[key] for r in rows]
            self._attr_native_value = ("no_exams" if not values else values[0]
                                       if len(set(values)) == 1 else "multiple")
            # Learning and confidence assessments are opt-in, like grades.
            if key != "current_learning_phase":
                fields = ("subject","exam_date",key,"reason") if key == "preparation_status" else ("subject","exam_date",key)
                self._attr_extra_state_attributes["exams"] = [{k:r[k] for k in fields} for r in rows]


class FamilyNotificationSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "last_family_notification"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self,manager):
        self.manager = manager
        device_id = f"{manager.entry.entry_id}_family"
        self._attr_unique_id = f"{device_id}_last_family_notification"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN,device_id)},name="DODENA MATHEMARCH",
                                            manufacturer="DODENA",model="MATHEMARCH",sw_version=VERSION)

    async def async_update(self):
        row = self.manager.store.data.get("family_notification",{})
        self._attr_native_value = datetime.fromisoformat(row["at"]) if row.get("at") else None
        self._attr_extra_state_attributes = {k:row[k] for k in ("kind","status") if k in row}


JOURNAL_PROGRESS = {"preparation_progress":"progress", "preparation_target":"target",
                    "topics_worked":"worked_percent", "topics_checked":"checked_percent",
                    "topics_verified":"verified_percent"}
JOURNAL_TOTALS = {"journal_today":"today", "journal_week":"week", "journal_month":"month",
                  "journal_school_year":"school_year", "journal_sessions":"sessions",
                  "journal_archived":"archived"}


def journal_entities(manager,profile):
    return [JournalSensor(manager,profile,key) for key in (*JOURNAL_PROGRESS,*JOURNAL_TOTALS,
             "preparation_gap","journal_open_goals","journal_closed_goals")]


class JournalSensor(ChildSensor):
    # Exam progress, like grades, is personal and should be deliberately enabled.
    _attr_entity_registry_enabled_default = False
    _attr_icon = "mdi:book-clock-outline"

    def __init__(self,manager,profile,key):
        super().__init__(manager,profile,key)
        self.key=key
        if key in JOURNAL_PROGRESS or key=="preparation_gap":
            self._attr_native_unit_of_measurement="%" if key!="preparation_gap" else "pp"
        elif key in JOURNAL_TOTALS and JOURNAL_TOTALS[key] in ("today","week","month","school_year"):
            self._attr_native_unit_of_measurement="min"

    async def async_update(self):
        state=self.child_state(); now=dt_util.now(); key=self.key
        self._attr_native_value=None
        self._attr_extra_state_attributes={}
        if key in JOURNAL_TOTALS:
            value=totals(state,now.date())
            self._attr_native_value=value[JOURNAL_TOTALS[key]]
            return
        diag=state.get("diagnostics",{})
        if diag.get("started", "")[:10]!=now.date().isoformat():
            return
        rows=[r for r in diag.get("result",{}).get("exam_preparation",[]) if "journal_progress" in r]
        rows.sort(key=lambda r:(r["exam_date"],r["subject"],r["exam_key"]))
        def value(row):
            p=row["journal_progress"]
            if key=="preparation_gap":
                return max(0,p["target"]-p["progress"])
            if key in ("journal_open_goals","journal_closed_goals"):
                return p["open_goals" if key=="journal_open_goals" else "closed_goals"]
            return p.get(JOURNAL_PROGRESS[key])
        if rows:
            self._attr_native_value=value(rows[0])
            self._attr_extra_state_attributes={"as_of":diag.get("progress_at"),"stale":bool(diag.get("progress_stale")),
                "exams":[{"subject":r["subject"],"date":r["exam_date"],"value":value(r),
                          "known_topics":r["journal_progress"]["known_topics"]} for r in rows]}


PHASE6_SENSOR_KEYS = ("phase6_minutes_today","phase6_cards_planned","phase6_weekly_progress","screen_time_weekly")


def phase6_entities(manager,profile):
    keys=PHASE6_SENSOR_KEYS if phase6_binding(profile) else ("screen_time_weekly",) if options(profile)["mode"]=="combined" else ()
    return [Phase6Sensor(manager,profile,key) for key in (*keys,"fulfillment_weekly")]


class Phase6Sensor(ChildSensor):
    _attr_entity_registry_enabled_default = False
    _attr_icon = "mdi:book-open-variant"

    def __init__(self,manager,profile,key):
        super().__init__(manager,profile,key)
        self.key = key
        self._attr_native_unit_of_measurement = {"phase6_minutes_today":"min","phase6_weekly_progress":"%","screen_time_weekly":"min","fulfillment_weekly":"%"}.get(key)

    async def async_update(self):
        state = self.child_state()
        today = dt_util.now().date().isoformat()
        info = phase6_state(self.profile,state,dt_util.now().date())
        fresh = info.get("date") == today and info.get("status") == "available"
        weekly = info.get("weekly") or {}
        receipt = state.get("screen_time",{})
        self._attr_native_value = None
        self._attr_extra_state_attributes = {"source_available":fresh,"today_coverage_complete":bool(fresh and info.get("today_coverage_complete"))}
        if self.key == "phase6_minutes_today":
            rows = [r for r in state.get("journal",{}).get("activities",{}).values()
                    if r.get("source") == "phase6" and r.get("completed_on") == today and r.get("status") == "completed"]
            if rows or (fresh and info.get("today_coverage_complete")):
                self._attr_native_value = round(sum(r.get("actual_seconds",0) for r in rows)/60,2)
        elif self.key == "phase6_cards_planned" and fresh and (info.get("recommendations") or info.get("today_coverage_complete")):
            self._attr_native_value = sum(r["cards"] for r in info.get("plan",[]))
        elif self.key == "phase6_weekly_progress" and fresh:
            self._attr_native_value = weekly.get("percent")
            self._attr_extra_state_attributes.update({k:weekly[k] for k in ("week_start","week_end") if k in weekly})
        elif self.key == "fulfillment_weekly":
            report=fulfillment_week(self.profile,state,dt_util.now().date())
            self._attr_native_value=report["percent"]
            self._attr_extra_state_attributes={k:report[k] for k in ("week_start","week_end","complete","components","blockers","excluded_days")}
        elif self.key == "screen_time_weekly" and receipt.get("week_start") == (dt_util.now().date()-timedelta(days=dt_util.now().weekday()+7)).isoformat():
            days = receipt.get("days",{})
            if len(days) == 7 and all(r.get("status") == "confirmed" for r in days.values()):
                self._attr_native_value = sum(r["minutes"] for r in days.values())
            self._attr_extra_state_attributes.update(week_start=receipt.get("week_start"),mode=receipt.get("mode"),
                                                     recorded_at=receipt.get("recorded_at"), manual=bool(receipt.get("manual")),
                                                     excluded_days=receipt.get("excluded_days",[]),
                                                     days={d:{"minutes":r["minutes"],"status":r["status"]} for d,r in days.items()})
