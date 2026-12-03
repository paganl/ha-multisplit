"""Setup and reconfiguration.

Setup walks through the four questions that have no sensible default -- the
outdoor sensor, the surplus sensor, the outdoor units and the rooms -- and
takes everything else from the shipped defaults. Reconfiguration reaches the
same answers again, a section at a time.

The answers live in the config entry's options. Nothing here writes to the
configuration directory: a `multisplit.yaml` or `questionnaire.yaml` already
there is offered as a starting point and read once, and `multisplit.export`
writes the live configuration back out for anyone who wants to keep it in a
repository. See DESIGN-configuration.md.

This module is deliberately thin. Deciding what a field is, validating an
answer and turning answers into a configuration all live in `generate.py`
and `configuration.py`, which are tested without Home Assistant.
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
import yaml

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .configuration import (
    ANSWERS,
    MissingAnswers,
    answers_of,
    build,
    import_from_disk,
    load_spec,
)
from .const import DOMAIN
from .core.config import ConfigError
from .generate import AnswerError, questions_of

_LOGGER = logging.getLogger(__name__)

#: Asked during setup, in this order. Everything else has a default.
_ESSENTIALS = ("outdoor_sensor", "surplus_sensor")

#: Collections with their own add-and-edit steps rather than a form field.
_COLLECTIONS = ("groups", "rooms")

#: Still edited as YAML, in the advanced section only. A curve is a list of
#: [outdoor, value] breakpoints and a pair is two numbers; neither has a
#: widget worth the name, both ship with measured defaults, and nobody
#: reaches them without meaning to.
_YAML_TYPES = ("curve", "pair")


# --------------------------------------------------------------------------
# Fields
# --------------------------------------------------------------------------


def _field(spec_field: dict, groups: list[str] | None = None) -> Any:
    """A selector for one question or one field of a record."""
    kind = spec_field.get("type", "number")

    if kind == "boolean":
        return selector.BooleanSelector()
    if kind == "choice":
        return selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[str(option) for option in spec_field["options"]],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )
    if kind == "group":
        return selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=groups or [], mode=selector.SelectSelectorMode.DROPDOWN
            )
        )
    if kind == "entity":
        return selector.EntitySelector(
            selector.EntitySelectorConfig(
                domain=spec_field["domain"], multiple=bool(spec_field.get("multiple"))
            )
        )
    if kind == "number":
        return selector.NumberSelector(
            selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX, step="any")
        )
    if kind in _YAML_TYPES:
        return selector.TextSelector(selector.TextSelectorConfig(multiline=True))
    # number_or_null and text: a box, because empty has to mean "not set" and
    # a number box cannot express that.
    return selector.TextSelector()


def _schema(fields: list[dict], current: dict, groups: list[str] | None = None) -> vol.Schema:
    """A form for these fields, prefilled from `current` where there is a value."""
    out: dict = {}
    for field in fields:
        name = field.get("name") or field["id"]
        value = current.get(name)
        if value is None:
            value = field.get("default")
        if isinstance(value, (list, dict)) and field.get("type") in _YAML_TYPES:
            value = yaml.safe_dump(value, default_flow_style=True).strip()
        elif isinstance(value, list) and field.get("type") == "text":
            value = ", ".join(str(item) for item in value)
        elif value is not None and field.get("type") in ("number_or_null", "text"):
            value = str(value)

        key = (
            vol.Optional(name)
            if value is None
            else vol.Optional(name, default=value)
        )
        out[key] = _field(field, groups)
    return vol.Schema(out)


def _value(field: dict, given: Any) -> Any:
    """One submitted field, as an answer. Raises AnswerError."""
    kind = field.get("type", "number")

    if isinstance(given, str):
        given = given.strip()
        if not given:
            return None
        if kind in _YAML_TYPES or kind == "number_or_null":
            try:
                return yaml.safe_load(given)
            except yaml.YAMLError as error:
                raise AnswerError(f"{field.get('label', field.get('name'))}: {error}") from error
        if kind == "text" and field.get("multiple"):
            return [part.strip() for part in given.split(",") if part.strip()]
        if kind == "slug":
            slug = given.lower().replace(" ", "_").replace("-", "_")
            if not slug.replace("_", "").isalnum():
                raise AnswerError(
                    f"{field.get('label', field.get('name'))}: letters, digits and "
                    f"underscores only, got {given!r}"
                )
            return slug
    if given == []:
        return None
    return given


def _record(question: dict, user_input: dict) -> dict:
    """One room or one outdoor unit, from its form. Raises AnswerError."""
    record: dict = {}
    for field in question["fields"]:
        value = _value(field, user_input.get(field["name"]))
        if value is None and field.get("type") == "entity" and field.get("multiple"):
            # An emptied list of entities is an answer -- "none" -- and the
            # loader wants it said: a missing key is an error there, so that
            # nothing is ever defaulted silently. Dropping it made the form
            # refuse the very thing its help text offers.
            record[field["name"]] = []
            continue
        if value is None:
            if not field.get("optional"):
                raise AnswerError(f"{field.get('label', field['name'])} is required")
            continue
        record[field["name"]] = value
    return record


# --------------------------------------------------------------------------
# Setup
# --------------------------------------------------------------------------


class _Collect:
    """The answers being gathered, shared by the setup and options flows."""

    spec: dict
    answers: dict

    def _questions(self) -> dict[str, dict]:
        return questions_of(self.spec)

    def _records(self, key: str) -> list[dict]:
        return list(self.answers.get(key) or [])

    def _group_keys(self) -> list[str]:
        return [group["key"] for group in self._records("groups")]

    async def _validated(self) -> list[str]:
        """Problems with the answers as they stand, through the real loader."""
        try:
            await self.hass.async_add_executor_job(build, self.spec, self.answers)
        except MissingAnswers as error:
            return [f"still unanswered: {item}" for item in error.missing]
        except AnswerError as error:
            return [str(error)]
        except ConfigError as error:
            return list(error.problems) or [str(error)]
        return []


class MultisplitConfigFlow(ConfigFlow, _Collect, domain=DOMAIN):
    """One entry per Home Assistant instance."""

    VERSION = 2

    def __init__(self) -> None:
        self.spec: dict = {}
        self.answers: dict = {}
        self._found: str | None = None
        self._found_answers: dict = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        self.spec = await self.hass.async_add_executor_job(load_spec)
        self._found_answers, self._found = await self.hass.async_add_executor_job(
            import_from_disk, self.hass.config.config_dir, self.spec
        )
        if self._found:
            return await self.async_step_found()
        return await self.async_step_essentials()

    async def async_step_found(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """An existing file in the configuration directory, offered as a start.

        Read once and never written. An upgrade from 0.7 lands here and
        answers nothing.
        """
        if user_input is None:
            rooms = self._found_answers.get("rooms") or []
            return self.async_show_form(
                step_id="found",
                data_schema=vol.Schema({vol.Required("import", default=True): bool}),
                description_placeholders={
                    "file": self._found,
                    "summary": f"{len(rooms)} room(s)",
                },
            )

        if not user_input["import"]:
            return await self.async_step_essentials()

        self.answers = dict(self._found_answers)
        problems = await self._validated()
        if problems:
            return self.async_show_form(
                step_id="found",
                data_schema=vol.Schema({vol.Required("import", default=False): bool}),
                errors={"base": "invalid_config"},
                description_placeholders={
                    "file": self._found,
                    "summary": "\n".join(problems),
                },
            )
        return self._create()

    async def async_step_essentials(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        questions = self._questions()
        fields = [questions[key] for key in _ESSENTIALS if key in questions]

        if user_input is not None:
            for question in fields:
                value = _value(question, user_input.get(question["id"]))
                if value is None:
                    if not question.get("optional"):
                        return self.async_show_form(
                            step_id="essentials",
                            data_schema=_schema(fields, self.answers),
                            errors={"base": "required"},
                        )
                    self.answers.pop(question["id"], None)
                else:
                    self.answers[question["id"]] = value
            return await self.async_step_group()

        return self.async_show_form(
            step_id="essentials", data_schema=_schema(fields, self.answers)
        )

    async def async_step_group(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await _add_record(self, "groups", "group", user_input, self.async_step_room)

    async def async_step_room(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await _add_record(self, "rooms", "room", user_input, self._finish)

    async def _finish(self) -> ConfigFlowResult:
        problems = await self._validated()
        if problems:
            return self.async_show_form(
                step_id="room",
                data_schema=_schema(
                    self._questions()["rooms"]["fields"], {}, self._group_keys()
                ),
                errors={"base": "invalid_config"},
                description_placeholders={"problems": "\n".join(problems)},
            )
        return self._create()

    @callback
    def _create(self) -> ConfigFlowResult:
        return self.async_create_entry(
            title="Multi-split climate control",
            data={},
            options={ANSWERS: self.answers},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MultisplitOptionsFlow:
        return MultisplitOptionsFlow()


async def _add_record(flow, key: str, step: str, user_input, then) -> ConfigFlowResult:
    """Add one entry to a collection, then offer to add another.

    Shared because adding an outdoor unit and adding a room differ only in
    which question describes the form.
    """
    question = flow._questions()[key]
    groups = flow._group_keys()

    if user_input is None:
        return flow.async_show_form(
            step_id=step,
            data_schema=_schema(question["fields"], {}, groups).extend(
                {vol.Required("add_another", default=False): bool}
            ),
            description_placeholders={"existing": str(len(flow._records(key)))},
        )

    again = bool(user_input.pop("add_another", False))
    try:
        record = _record(question, user_input)
    except AnswerError as error:
        return flow.async_show_form(
            step_id=step,
            data_schema=_schema(question["fields"], user_input, groups).extend(
                {vol.Required("add_another", default=False): bool}
            ),
            errors={"base": "invalid_answer"},
            description_placeholders={"problems": str(error)},
        )

    records = flow._records(key)
    records = [item for item in records if item["key"] != record["key"]] + [record]
    flow.answers[key] = records

    if again:
        return await getattr(flow, f"async_step_{step}")()
    return await then()


# --------------------------------------------------------------------------
# Reconfiguration
# --------------------------------------------------------------------------


class MultisplitOptionsFlow(OptionsFlow, _Collect):
    """The same answers again, a section at a time."""

    def __init__(self) -> None:
        self.spec: dict = {}
        self.answers: dict = {}
        self._section: dict | None = None
        self._editing: str | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if not self.spec:
            self.spec = await self.hass.async_add_executor_job(load_spec)
            self.answers = answers_of(self.config_entry)
        return self.async_show_menu(
            step_id="init",
            menu_options=["essentials", "rooms", "groups", "advanced"],
        )

    # -- the four that have no default ---------------------------------

    async def async_step_essentials(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        questions = self._questions()
        fields = [questions[key] for key in _ESSENTIALS if key in questions]

        if user_input is None:
            return self.async_show_form(
                step_id="essentials", data_schema=_schema(fields, self.answers)
            )

        for question in fields:
            value = _value(question, user_input.get(question["id"]))
            if value is None:
                self.answers.pop(question["id"], None)
            else:
                self.answers[question["id"]] = value
        return await self._save("essentials", _schema(fields, self.answers))

    # -- rooms and outdoor units ---------------------------------------

    async def async_step_rooms(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._pick("rooms", "room")

    async def async_step_groups(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._pick("groups", "group")

    async def _pick(self, key: str, step: str) -> ConfigFlowResult:
        # Nothing chosen yet: "add" from this menu means a new record.
        self._editing = None
        existing = [item["key"] for item in self._records(key)]
        return self.async_show_menu(
            step_id=key, menu_options=[f"edit_{step}", f"add_{step}"] if existing else [f"add_{step}"]
        )

    # Adding and editing share a form, and so a step. The submission comes
    # back here either way, so which record it is for has to be remembered:
    # without it "Remove this one" removed nothing, and changing a key left
    # the old record behind beside the new one.
    async def async_step_add_room(self, user_input=None) -> ConfigFlowResult:
        return await self._one("rooms", "add_room", self._editing, user_input)

    async def async_step_add_group(self, user_input=None) -> ConfigFlowResult:
        return await self._one("groups", "add_group", self._editing, user_input)

    async def async_step_edit_room(self, user_input=None) -> ConfigFlowResult:
        return await self._choose("rooms", "room", user_input)

    async def async_step_edit_group(self, user_input=None) -> ConfigFlowResult:
        return await self._choose("groups", "group", user_input)

    async def _choose(self, key: str, step: str, user_input) -> ConfigFlowResult:
        existing = [item["key"] for item in self._records(key)]
        if user_input is None:
            return self.async_show_form(
                step_id=f"edit_{step}",
                data_schema=vol.Schema(
                    {
                        vol.Required("which"): selector.SelectSelector(
                            selector.SelectSelectorConfig(
                                options=existing, mode=selector.SelectSelectorMode.LIST
                            )
                        )
                    }
                ),
            )
        self._editing = user_input["which"]
        return await self._one(key, f"add_{step}", user_input["which"], None)

    async def _one(self, key: str, step: str, which: str | None, user_input) -> ConfigFlowResult:
        """Add or edit one record. `remove` deletes it."""
        question = self._questions()[key]
        records = self._records(key)
        current = next((r for r in records if r["key"] == which), {}) if which else {}
        groups = self._group_keys()

        def form(prefill: dict, **kwargs) -> ConfigFlowResult:
            schema = _schema(question["fields"], prefill, groups)
            if which:
                schema = schema.extend({vol.Optional("remove", default=False): bool})
            return self.async_show_form(step_id=step, data_schema=schema, **kwargs)

        if user_input is None:
            return form(current)

        if user_input.pop("remove", False) and which:
            self.answers[key] = [r for r in records if r["key"] != which]
            return await self._save(step, _schema(question["fields"], {}, groups))

        try:
            record = _record(question, user_input)
        except AnswerError as error:
            return form(
                user_input,
                errors={"base": "invalid_answer"},
                description_placeholders={"problems": str(error)},
            )

        keep = which or record["key"]
        self.answers[key] = [r for r in records if r["key"] != keep] + [record]

        if key == "groups" and not any(
            room.get("group") == record["key"] for room in self._records("rooms")
        ):
            # An outdoor unit nobody is on is not a valid configuration, so
            # saving here would always be refused. Ask for its first room
            # instead, and save the two together -- the order setup asks in.
            self._editing = None
            return self.async_show_form(
                step_id="add_room",
                data_schema=_schema(
                    self._questions()["rooms"]["fields"],
                    {"group": record["key"]},
                    self._group_keys(),
                ),
            )
        return await self._save(step, _schema(question["fields"], record, groups))

    # -- everything that has a default ---------------------------------

    async def async_step_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        titles = [
            section["title"]
            for section in self.spec["sections"]
            if any(self._tunable(q) for q in section["questions"])
        ]
        if user_input is None:
            return self.async_show_form(
                step_id="advanced",
                data_schema=vol.Schema(
                    {
                        vol.Required("section"): selector.SelectSelector(
                            selector.SelectSelectorConfig(
                                options=titles, mode=selector.SelectSelectorMode.LIST
                            )
                        )
                    }
                ),
            )
        self._section = next(
            s for s in self.spec["sections"] if s["title"] == user_input["section"]
        )
        return await self.async_step_tune()

    @staticmethod
    def _tunable(question: dict) -> bool:
        return question["id"] not in _ESSENTIALS and question["id"] not in _COLLECTIONS

    async def async_step_tune(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._section is not None
        fields = [q for q in self._section["questions"] if self._tunable(q)]
        schema = _schema(fields, self.answers)

        if user_input is None:
            return self.async_show_form(
                step_id="tune",
                data_schema=schema,
                description_placeholders={"section": self._section["title"]},
            )

        problems: list[str] = []
        for question in fields:
            try:
                value = _value(question, user_input.get(question["id"]))
            except AnswerError as error:
                problems.append(str(error))
                continue
            # Back to the shipped default: stop storing an override, so a
            # later release improving that default reaches this installation.
            if value is None or value == question.get("default"):
                self.answers.pop(question["id"], None)
            else:
                self.answers[question["id"]] = value

        if problems:
            return self.async_show_form(
                step_id="tune",
                data_schema=schema,
                errors={"base": "invalid_answer"},
                description_placeholders={
                    "section": self._section["title"],
                    "problems": "\n".join(problems),
                },
            )
        return await self._save("tune", schema)

    # -- saving --------------------------------------------------------

    async def _save(self, step: str, schema: vol.Schema) -> ConfigFlowResult:
        """Validate the whole configuration before any of it is kept."""
        problems = await self._validated()
        if problems:
            return self.async_show_form(
                step_id=step,
                data_schema=schema,
                errors={"base": "invalid_config"},
                description_placeholders={"problems": "\n".join(problems)},
            )
        return self.async_create_entry(title="", data={ANSWERS: self.answers})
