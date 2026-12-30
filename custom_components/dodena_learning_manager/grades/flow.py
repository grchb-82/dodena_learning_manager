"""Grade book forms inside the integration's administrator options flow."""
import voluptuous as vol
from homeassistant.helpers import selector
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
from .actions import execute
from .book import KINDS, new_book, period
from .scales import school_policy


def select(options):
    return selector.SelectSelector(selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN))


def grade_schema(old):
    def required(key, default):
        return vol.Required(key, default=old.get(key, default))
    return vol.Schema({required("subject", ""): str,
                       required("date", dt_util.now().date().isoformat()): str,
                       required("kind", "exam"): select(list(KINDS)),
                       required("grade", ""): str,
                       required("scale", "grade"): select(["grade","points"]),
                       vol.Optional("weight", default="" if old.get("weight") is None else str(old["weight"])): str,
                       vol.Optional("exam", default=old.get("exam", "")): str,
                       vol.Optional("note", default=old.get("note", "")): str})


class GradeOptionsMixin:
    async def async_step_grades(self, user_input=None):
        if not self._data["children"]:
            return self.async_abort(reason="no_children")
        if user_input:
            self._grade_child = user_input["child_id"]
            return await self.async_step_grade_menu()
        return self.async_show_form(step_id="grades", data_schema=self._child_choice())

    async def async_step_grade_menu(self, user_input=None):
        return self.async_show_menu(step_id="grade_menu", menu_options=["grade_add", "grade_edit", "grade_delete", "grade_target", "grade_weight", "grade_report"])

    def _grade_manager(self):
        return getattr(self.config_entry, "runtime_data", None)

    def _grade_rows(self):
        manager = self._grade_manager()
        if manager is None or manager.stopping:
            return {}
        return manager.store.data["children"].get(self._grade_child, {}).get("grade_book", new_book())["grades"]

    async def _grade_save(self, action, data):
        manager = self._grade_manager()
        if manager is None:
            raise ServiceValidationError("Learning Manager not loaded")
        return await execute(manager, action, {"child": self._grade_child, **data})

    async def _grade_form(self, step, action, user_input, old):
        errors = {}
        if user_input is not None:
            data = dict(user_input)
            if not data.get("weight"):
                data.pop("weight", None)
            if action == "update_grade":
                data["grade_id"] = self._grade_id
            try:
                await self._grade_save(action, data)
                return await self.async_step_grade_saved()
            except ServiceValidationError:
                errors["base"] = "invalid_grade"
        values = dict(user_input or old)
        if user_input is None:
            if old.get("assessment"):
                values.update(grade=old["assessment"]["original"],scale=old["assessment"]["scale"])
            elif not old:
                manager=self._grade_manager()
                profile=next((p for p in manager.config["children"] if p["id"]==self._grade_child),None) if manager else None
                if profile:
                    values["scale"]=school_policy(manager.config,profile)["scale"]
        if "grade" in values:
            values["grade"] = str(values["grade"])
        return self.async_show_form(step_id=step, data_schema=grade_schema(values), errors=errors)

    async def async_step_grade_add(self, user_input=None):
        return await self._grade_form("grade_add", "add_grade", user_input, {})

    def _grade_choice(self):
        rows = self._grade_rows()
        return vol.Schema({vol.Required("grade_id"): select([
            {"value": key, "label": f"{row['date']} · {row['subject']} · {row.get('assessment',{}).get('original',row['grade'])} · {row['kind']}"}
            for key, row in sorted(rows.items(), key=lambda pair: pair[1]["date"], reverse=True)])})

    async def async_step_grade_edit(self, user_input=None):
        if user_input:
            self._grade_id = user_input["grade_id"]
            return await self.async_step_grade_edit_form()
        if not self._grade_rows():
            return self.async_abort(reason="no_grades")
        return self.async_show_form(step_id="grade_edit", data_schema=self._grade_choice())

    async def async_step_grade_edit_form(self, user_input=None):
        old = self._grade_rows().get(self._grade_id)
        if old is None:
            return self.async_abort(reason="no_grades")
        return await self._grade_form("grade_edit_form", "update_grade", user_input, old)

    async def async_step_grade_delete(self, user_input=None):
        if user_input:
            self._grade_id = user_input["grade_id"]
            return await self.async_step_grade_confirm()
        if not self._grade_rows():
            return self.async_abort(reason="no_grades")
        return self.async_show_form(step_id="grade_delete", data_schema=self._grade_choice())

    async def async_step_grade_confirm(self, user_input=None):
        if user_input is not None:
            if not user_input["confirm"]:
                return await self.async_step_grade_menu()
            try:
                await self._grade_save("delete_grade", {"grade_id": self._grade_id})
                return await self.async_step_grade_saved()
            except ServiceValidationError:
                return self.async_abort(reason="no_grades")
        return self.async_show_form(step_id="grade_confirm", data_schema=vol.Schema({vol.Required("confirm", default=False): bool}))

    async def _setting(self, step, action, user_input, schema):
        errors = {}
        if user_input is not None:
            try:
                await self._grade_save(action, user_input)
                return await self.async_step_grade_saved()
            except ServiceValidationError:
                errors["base"] = "invalid_grade"
        return self.async_show_form(step_id=step, data_schema=vol.Schema(schema), errors=errors)

    async def async_step_grade_target(self, user_input=None):
        return await self._setting("grade_target", "set_target", user_input,
                                   {vol.Required("subject"): str, vol.Required("target"): str})

    async def async_step_grade_weight(self, user_input=None):
        return await self._setting("grade_weight", "set_weight", user_input,
                                   {vol.Required("subject"): str, vol.Required("kind"): select(list(KINDS)), vol.Required("weight"): str})

    async def async_step_grade_report(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = {"school_year": user_input["school_year"]}
            if user_input["half"] != "all":
                data["half"] = int(user_input["half"])
            try:
                report = await self._grade_save("get_grades", data)
            except ServiceValidationError:
                errors["base"] = "invalid_grade"
            else:
                lines = [f"{subject}: {values['average'] if values['average'] is not None else '—'} / {values['target'] if values['target'] is not None else '—'} ({values['count']})"
                         for subject, values in report["subjects"].items()]
                # Avoid interpreting a user-supplied subject as HTML or Markdown.
                import html
                self._grade_report = "\n\n".join(html.escape(line).replace("*", "\\*").replace("_", "\\_").replace("[", "\\[").replace("]", "\\]") for line in lines)[:3500] or "—"
                self._grade_report_average = str(report["average"] if report["average"] is not None else "—")
                return await self.async_step_grade_report_view()
        return self.async_show_form(step_id="grade_report", data_schema=vol.Schema({
            vol.Required("school_year", default=period(dt_util.now().date())[0]): str,
            vol.Required("half", default="all"): select(["all", "1", "2"])}), errors=errors)

    async def async_step_grade_report_view(self, user_input=None):
        if user_input is not None:
            return await self.async_step_grade_menu()
        return self.async_show_form(step_id="grade_report_view", data_schema=vol.Schema({}),
                                    description_placeholders={"report": self._grade_report, "average": self._grade_report_average})

    async def async_step_grade_saved(self, user_input=None):
        if user_input is not None:
            return await self.async_step_grade_menu()
        return self.async_show_form(step_id="grade_saved", data_schema=vol.Schema({}))
