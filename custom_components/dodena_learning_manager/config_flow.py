"""One family entry; add or edit child profiles using selectors."""
from datetime import date
import re
from uuid import uuid4
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
from .const import DOMAIN, AGE_BANDS, REQUIRED_TODO_FEATURES


def entity(domain):
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))


def choice(options):
    return selector.SelectSelector(selector.SelectSelectorConfig(options=options,mode=selector.SelectSelectorMode.DROPDOWN))


def field(name,default):
    return vol.Required(name,default=default) if default is not None else vol.Required(name)


def optional(name,default=""):
    return vol.Optional(name,default=default)


def profile_schema(provider,old):
    return vol.Schema({
        field("name",old.get("name")):str,
        optional("birthday",old.get("birthday","")):str,
        field("age_band",old.get("age_band","13-15")):choice(list(AGE_BANDS)),
        field("exams",old.get("exams")):entity("calendar"),
        field("timetable",old.get("timetable")):entity("calendar"),
        field("homework",old.get("homework")):entity("sensor" if provider=="untis" else "todo"),
        field("todo",old.get("todo")):entity("todo"),
        optional("notify",old.get("notify","")):str,
        optional("budget_override",old.get("budget_override",0)):vol.All(vol.Coerce(int),vol.Range(min=0,max=180)),
        optional("include_backlog",old.get("include_backlog",False)):bool,
    })


def notify_valid(hass,value):
    if not re.fullmatch(r"notify\.[a-z0-9_]+",value):
        return False
    return hass.states.get(value) is not None or (value.startswith("notify.mobile_app_") and hass.services.has_service("notify",value.split(".",1)[1]))


def validate_profile(hass,provider,data,others,parents=()):
    name=data["name"].strip()
    if not name or len(name)>60 or any(p["name"].casefold()==name.casefold() for p in others):
        return "invalid_name"
    try:
        if data.get("birthday"):
            birthday=date.fromisoformat(data["birthday"].strip())
            if birthday>dt_util.now().date() or birthday.year<1900:
                raise ValueError
    except ValueError:
        return "invalid_birthday"
    if data["exams"]==data["timetable"] or data["todo"]==data["homework"]:
        return "same_source_target"
    if any(data["todo"]==p["todo"] or data["todo"]==p["homework"] or data["homework"]==p["todo"] or data["homework"]==p["homework"] or data["exams"]==p["exams"] for p in others):
        return "duplicate_source"
    if any(hass.states.get(data[field]) is None for field in ("exams","timetable")):
        return "invalid_calendar"
    state=hass.states.get(data["todo"])
    if not state or int(state.attributes.get("supported_features",0)) & REQUIRED_TODO_FEATURES != REQUIRED_TODO_FEATURES:
        return "unsupported_todo"
    source=hass.states.get(data["homework"])
    if not source or (provider=="untis" and not isinstance(source.attributes.get("homeworks"),list)):
        return "invalid_homework"
    if data.get("notify") and (not notify_valid(hass,data["notify"].strip()) or data["notify"].strip() in parents or any(p.get("notify")==data["notify"].strip() for p in others)):
        return "invalid_notify"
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
            return await self.async_step_child()
        return self.async_show_form(step_id="provider",data_schema=vol.Schema({field("provider","untis"):choice(["untis","schulmanager"])}))

    async def async_step_child(self,user_input=None):
        errors={}
        if user_input is not None:
            error=validate_profile(self.hass,self._provider,user_input,[],self._parents)
            if not error:
                profile={**user_input,"id":uuid4().hex,"provider":self._provider,"name":user_input["name"].strip(),"birthday":user_input.get("birthday","").strip(),"notify":user_input.get("notify","").strip()}
                return self.async_create_entry(title="DODENA Learning Manager",data={"parents":self._parents,"children":[profile]})
            errors["base"]=error
        return self.async_show_form(step_id="child",data_schema=profile_schema(self._provider,user_input or {}),errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry):
        return FamilyOptions()


class FamilyOptions(config_entries.OptionsFlow):
    async def async_step_init(self,user_input=None):
        data=self.config_entry.options or self.config_entry.data
        self._data={"parents":list(data["parents"]),"children":[dict(p) for p in data["children"]]}
        return self.async_show_menu(step_id="init",menu_options=["add","edit","remove","parents"])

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
            return await self.async_step_child()
        return self.async_show_form(step_id="provider",data_schema=vol.Schema({field("provider",self._old.get("provider","untis")):choice(["untis","schulmanager"])}))

    async def async_step_child(self,user_input=None):
        others=[p for p in self._data["children"] if p["id"]!=self._old.get("id")]
        errors={}
        if user_input is not None:
            error=validate_profile(self.hass,self._provider,user_input,others,self._data["parents"])
            if not error:
                profile={**user_input,"id":self._old.get("id",uuid4().hex),"provider":self._provider,"name":user_input["name"].strip(),"birthday":user_input.get("birthday","").strip(),"notify":user_input.get("notify","").strip()}
                self._data["children"]=others+[profile]
                return self.async_create_entry(title="",data=self._data)
            errors["base"]=error
        old=dict(self._old)
        if old.get("provider")!=self._provider:
            old.pop("homework",None)
        return self.async_show_form(step_id="child",data_schema=profile_schema(self._provider,user_input or old),errors=errors)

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
            if parents is not None and not any(p.get("notify") in parents for p in self._data["children"]):
                self._data["parents"]=parents
                return self.async_create_entry(title="",data=self._data)
            errors["base"]="invalid_notify"
        return self.async_show_form(step_id="parents",data_schema=parent_schema(self._data["parents"]),errors=errors)
