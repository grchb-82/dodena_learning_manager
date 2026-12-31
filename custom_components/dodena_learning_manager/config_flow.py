"""One family entry; add or edit child profiles using selectors."""
from datetime import date
import re
from uuid import uuid4
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
from .const import DOMAIN, AGE_BANDS, REQUIRED_TODO_FEATURES
from .notifications import DEFAULTS, settings, validated
from .planning.budget import age_band
from .grades.flow import GradeOptionsMixin
from .external_options import ExternalOptionsMixin
from .providers.homework import AGE_LIMITS, HomeworkPolicy
from .providers.subjects import parse_subjects, subjects_text
from .providers.companion import conflicts, feedback_route, migrate_profile
from .planning.pedagogy import (SCHOOL_MODELS, HOMEWORK_MODELS, SCHOOL_TYPES, LEVELS,
                                 STRATEGIES, REST_DAYS, needs_homework_source, parse_levels, day_plan)


def entity(domain):
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))


def choice(options):
    return selector.SelectSelector(selector.SelectSelectorConfig(options=options,mode=selector.SelectSelectorMode.DROPDOWN))


def translated_choice(key, options):
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=list(options), translation_key=key, mode=selector.SelectSelectorMode.DROPDOWN))


def field(name,default):
    return vol.Required(name,default=default) if default is not None else vol.Required(name)


def optional(name,default=""):
    return vol.Optional(name,default=default)


def identity_schema(old):
    return vol.Schema({field("name", old.get("name")): str,
                       optional("birthday", old.get("birthday", "")): str})


def identity_error(data, others):
    name = data["name"].strip()
    if not name or len(name)>60 or any(p["name"].casefold()==name.casefold() for p in others):
        return "invalid_name"
    try:
        if data.get("birthday"):
            birthday = date.fromisoformat(data["birthday"].strip())
            if birthday > dt_util.now().date() or birthday.year < 1900:
                raise ValueError
    except ValueError:
        return "invalid_birthday"
    return None


def homework_selector(hass, provider, old):
    if provider != "untis":
        return entity("todo")
    ids = [state.entity_id for state in hass.states.async_all("sensor")
           if isinstance(state.attributes.get("homeworks"), list)]
    # Keep an existing temporarily unavailable source visible, but validate on save.
    previous = old.get("homework", "")
    if previous.startswith("sensor."):
        state = hass.states.get(previous)
        if state is None or state.state in ("unavailable", "unknown"):
            ids.append(previous)
    if not ids:
        # Empty select instead of exposing every unrelated sensor.
        return choice([])
    return selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", include_entities=sorted(set(ids))))


def profile_schema(hass,provider,old,identity):
    old = migrate_profile(hass, old)
    policy = HomeworkPolicy.from_profile(old)
    return vol.Schema({
        **({field("age_band",old.get("age_band","13-15")):choice(list(AGE_BANDS))} if not identity.get("birthday") else {}),
        field("exams",old.get("exams")):entity("calendar"),
        field("timetable",old.get("timetable")):entity("calendar"),
        (vol.Optional("homework", default=old["homework"]) if old.get("homework") else vol.Optional("homework")):homework_selector(hass, provider, old),
        field("todo",old.get("todo")):entity("todo"),
        optional("notify",old.get("notify","")):str,
        optional("budget_override",old.get("budget_override",0)):vol.All(vol.Coerce(int),vol.Range(min=0,max=180)),
        optional("deduct_homework",policy.deduct):bool,
        optional("homework_max_age",policy.max_age):choice(list(AGE_LIMITS)),
        optional("include_undated",policy.include_undated):bool,
        optional("grade_planning",old.get("grade_planning",False)):bool,
        optional("school_model",old.get("school_model","auto")):translated_choice("school_model", SCHOOL_MODELS),
        optional("fallback_school_minutes",old.get("fallback_school_minutes",0)):vol.All(vol.Coerce(int),vol.Range(min=0,max=720)),
        optional("homework_model",old.get("homework_model","home")):translated_choice("homework_model", HOMEWORK_MODELS),
        optional("homework_home_percent",old.get("homework_home_percent",50)):vol.All(vol.Coerce(int),vol.Range(min=0,max=100)),
        optional("school_type",old.get("school_type","unknown")):translated_choice("school_type", SCHOOL_TYPES),
        optional("grade_year",old.get("grade_year",0)):vol.All(vol.Coerce(int),vol.Range(min=0,max=13)),
        optional("education_level",old.get("education_level","auto")):translated_choice("education_level", LEVELS),
        optional("subject_levels_text",old.get("subject_levels_text", "; ".join(f"{k}={v}" for k,v in old.get("subject_levels",{}).items()))):str,
        optional("untaken_subjects",subjects_text(old.get("untaken_subjects"))):str,
        optional("budget_strategy",old.get("budget_strategy","flexible")):translated_choice("budget_strategy", STRATEGIES),
        optional("rest_day",old.get("rest_day","auto")):translated_choice("rest_day", REST_DAYS),
        optional("feedback_enabled",old.get("feedback_enabled",False)):bool,
        optional("load_feedback",old.get("load_feedback",False)):bool,
        optional("feedback_adaptive",old.get("feedback_adaptive",True)):bool,
        optional("feedback_parent_help",old.get("feedback_parent_help",False)):bool,
        optional("feedback_frequency",old.get("feedback_frequency","3")):translated_choice("feedback_frequency", ("1","3","7")),
        optional("feedback_user",old.get("feedback_user","")):str,
        optional("notify_exam_reminders",old.get("notify_exam_reminders",True)):bool,
        optional("notify_after_school",old.get("notify_after_school",True)):bool,
        optional("notify_evening_summary",old.get("notify_evening_summary",True)):bool,
    })


def normalized_identity(data):
    return {"name": data["name"].strip(), "birthday": data.get("birthday", "").strip()}


def complete_profile(data, identity):
    result = {**data, **identity, "notify": data.get("notify", "").strip()}
    result.setdefault("homework", "")
    result.pop("feedback_notify", None)
    result["feedback_user"] = result.get("feedback_user", "").strip().lower()
    result["age_band"] = age_band(result.get("birthday"), result.get("age_band", "13-15"), dt_util.now().date())
    return result


def budget_preview(identity, old):
    today = dt_util.now().date()
    if not identity.get("birthday") and "age_band" not in old:
        return {"band": "—", "budget": "—"}
    profile = {**old, **identity}
    band = age_band(profile.get("birthday"), profile.get("age_band", "13-15"), today)
    return {"band": band, "budget": str(day_plan(profile, today, None, dt_util.now().tzinfo, [], {}).guide)}


def notify_valid(hass,value):
    if value == "notify.signal" or not re.fullmatch(r"notify\.[a-z0-9_]+",value):
        return False
    return hass.states.get(value) is not None or (value.startswith("notify.mobile_app_") and hass.services.has_service("notify",value.split(".",1)[1]))


def validate_profile(hass,provider,data,others,parents=()):
    if error := identity_error(data, others):
        return error
    if any(data.get(key, default) not in allowed for key, default, allowed in (
        ("school_model", "auto", SCHOOL_MODELS), ("homework_model", "home", HOMEWORK_MODELS),
        ("school_type", "unknown", SCHOOL_TYPES), ("education_level", "auto", LEVELS),
        ("budget_strategy", "flexible", STRATEGIES), ("rest_day", "auto", REST_DAYS),
        ("feedback_frequency", "3", ("1", "3", "7")))):
        return "invalid_learning_profile"
    try:
        levels = parse_levels(data.get("subject_levels_text", ""))
    except ValueError:
        return "invalid_subject_levels"
    try:
        untaken = parse_subjects(data.get("untaken_subjects", ""))
    except ValueError:
        return "invalid_untaken_subjects"
    use_homework = needs_homework_source(data)
    source_id = data.get("homework", "") if use_homework else ""
    for key, domain in (("exams", "calendar"), ("timetable", "calendar"), ("todo", "todo")):
        if not data[key].startswith(domain + "."):
            return "invalid_calendar" if domain == "calendar" else "unsupported_todo"
    if use_homework and not source_id.startswith(("sensor" if provider == "untis" else "todo") + "."):
        return "invalid_homework"
    if data["exams"] == data["timetable"] or data["todo"] == data.get("homework"):
        return "same_source_target"
    for p in others:
        other_source = p.get("homework", "")
        if (data["todo"] in (p["todo"], other_source) or data["exams"] == p["exams"]
                or (source_id and source_id in (p["todo"], other_source))):
            return "duplicate_source"
    if any(hass.states.get(data[field]) is None for field in ("exams","timetable")):
        return "invalid_calendar"
    state=hass.states.get(data["todo"])
    if not state or int(state.attributes.get("supported_features",0)) & REQUIRED_TODO_FEATURES != REQUIRED_TODO_FEATURES:
        return "unsupported_todo"
    if use_homework:
        source=hass.states.get(source_id)
        if not source or source.state in ("unavailable", "unknown") or (provider=="untis" and not isinstance(source.attributes.get("homeworks"),list)):
            return "invalid_homework"
    if data.get("feedback_enabled") or data.get("load_feedback"):
        if not feedback_route(hass, data, others, parents):
            return "invalid_feedback_notify"
    if data.get("feedback_user") and not re.fullmatch(r"[a-fA-F0-9]{32}", data["feedback_user"]):
        return "invalid_feedback_user"
    if data.get("notify") and (not notify_valid(hass,data["notify"].strip()) or conflicts(hass, data["notify"].strip(), others, parents)):
        return "invalid_notify"
    data["subject_levels"] = levels
    data["untaken_subjects"] = untaken
    data.pop("subject_levels_text", None)
    return None


def parent_schema(old):
    return vol.Schema({optional("parents",", ".join(old)):str})


def parse_parents(hass,value):
    parents=list(dict.fromkeys(v.strip() for v in re.split(r"[,\n]",value) if v.strip()))
    return parents if all(notify_valid(hass,v) for v in parents) else None


class FamilyFlow(config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1

    async def async_step_user(self,user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors={}
        if user_input is not None:
            parents=parse_parents(self.hass,user_input.get("parents",""))
            if parents is not None:
                self._parents=parents
                return await self.async_step_provider()
            errors["base"]="invalid_notify"
        return self.async_show_form(step_id="user",data_schema=parent_schema([]),errors=errors)

    async def async_step_provider(self,user_input=None):
        if user_input:
            self._provider=user_input["provider"]
            return await self.async_step_identity()
        return self.async_show_form(step_id="provider",data_schema=vol.Schema({field("provider","untis"):choice(["untis","schulmanager"])}))

    async def async_step_identity(self,user_input=None):
        errors = {}
        if user_input is not None:
            error = identity_error(user_input, [])
            if not error:
                self._identity = normalized_identity(user_input)
                return await self.async_step_child()
            errors["base"] = error
        return self.async_show_form(step_id="identity", data_schema=identity_schema(user_input or {}), errors=errors)

    async def async_step_child(self,user_input=None):
        errors={}
        if user_input is not None:
            data = complete_profile(user_input, self._identity)
            error=validate_profile(self.hass,self._provider,data,[],self._parents)
            if not error:
                profile={**data,"id":uuid4().hex,"provider":self._provider}
                return self.async_create_entry(title="DODENA MATHEMARCH",data={"parents":self._parents,"children":[profile]})
            errors["base"]=error
        return self.async_show_form(step_id="child",data_schema=profile_schema(self.hass,self._provider,user_input or {},self._identity),errors=errors,description_placeholders=budget_preview(self._identity,user_input or {}))

    @staticmethod
    def async_get_options_flow(config_entry):
        return FamilyOptions()


class FamilyOptions(GradeOptionsMixin, ExternalOptionsMixin, config_entries.OptionsFlow):
    async def async_step_init(self,user_input=None):
        data=self.config_entry.options or self.config_entry.data
        self._data={**data,"parents":list(data["parents"]),"children":[dict(p) for p in data["children"]]}
        return self.async_show_menu(step_id="init",menu_options=["add","edit","remove","parents","grades","notifications","phase6","screen_time","panel_access","guardians"])

    async def async_step_add(self,user_input=None):
        self._old={}
        return await self.async_step_provider(user_input)

    async def async_step_edit(self,user_input=None):
        if not self._data["children"]:
            return await self.async_step_add()
        if user_input:
            self._old=next(p for p in self._data["children"] if p["id"]==user_input["child_id"])
            return await self.async_step_provider()
        return self.async_show_form(step_id="edit",data_schema=self._child_choice())

    def _child_choice(self):
        opts=[{"value":p["id"],"label":p["name"]} for p in self._data["children"]]
        return vol.Schema({vol.Required("child_id"):choice(opts)})

    async def async_step_provider(self,user_input=None):
        if user_input:
            self._provider=user_input["provider"]
            return await self.async_step_identity()
        return self.async_show_form(step_id="provider",data_schema=vol.Schema({field("provider",self._old.get("provider","untis")):choice(["untis","schulmanager"])}))

    async def async_step_identity(self,user_input=None):
        others=[p for p in self._data["children"] if p["id"]!=self._old.get("id")]
        errors = {}
        if user_input is not None:
            error = identity_error(user_input, others)
            if not error:
                self._identity = normalized_identity(user_input)
                return await self.async_step_child()
            errors["base"] = error
        return self.async_show_form(step_id="identity", data_schema=identity_schema(user_input or self._old), errors=errors)

    async def async_step_child(self,user_input=None):
        others=[p for p in self._data["children"] if p["id"]!=self._old.get("id")]
        errors={}
        if user_input is not None:
            data = complete_profile(user_input, self._identity)
            error=validate_profile(self.hass,self._provider,data,others,self._data["parents"])
            if not error:
                profile={**{k:self._old[k] for k in ("phase6","screen_time","panel_user","advanced","signal","grading_school") if k in self._old},
                         **data,"id":self._old.get("id",uuid4().hex),"provider":self._provider}
                self._data["children"]=others+[profile]
                return self.async_create_entry(title="",data=self._data)
            errors["base"]=error
        old=dict(self._old)
        if old.get("provider")!=self._provider:
            old.pop("homework",None)
        values = user_input or old
        return self.async_show_form(step_id="child",data_schema=profile_schema(self.hass,self._provider,values,self._identity),errors=errors,description_placeholders=budget_preview(self._identity,values))

    async def async_step_remove(self,user_input=None):
        if not self._data["children"]:
            return self.async_abort(reason="no_children")
        if user_input:
            self._data["children"]=[p for p in self._data["children"] if p["id"]!=user_input["child_id"]]
            return self.async_create_entry(title="",data=self._data)
        return self.async_show_form(step_id="remove",data_schema=self._child_choice())

    async def async_step_parents(self,user_input=None):
        errors={}
        if user_input is not None:
            parents=parse_parents(self.hass,user_input.get("parents",""))
            if parents is not None and not any(conflicts(self.hass, target, self._data["children"]) for target in parents):
                self._data["parents"]=parents
                return self.async_create_entry(title="",data=self._data)
            errors["base"]="invalid_notify"
        return self.async_show_form(step_id="parents",data_schema=parent_schema(self._data["parents"]),errors=errors)

    async def async_step_notifications(self,user_input=None):
        errors = {}
        values = settings(self._data)
        if user_input is not None:
            try:
                self._data["notifications"] = validated({**values,**user_input})
            except ValueError:
                errors["base"] = "invalid_notification_schedule"
                values.update(user_input)
            else:
                return self.async_create_entry(title="",data=self._data)
        schema = vol.Schema({optional(key,values[key]):type(default) for key,default in DEFAULTS.items()})
        return self.async_show_form(step_id="notifications",data_schema=schema,errors=errors)
