"""Reconfiguration, against a real Home Assistant.

The options flow is the only way to change an installation once it exists,
and every path through it ends in the same place: the whole configuration is
validated before any of it is kept. These walk each path, and each way of
being refused.
"""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
)

from custom_components.multisplit import configuration  # noqa: E402
from custom_components.multisplit.const import DOMAIN  # noqa: E402

ANSWERS = configuration.ANSWERS


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def _answers() -> dict:
    return {
        "outdoor_sensor": "sensor.outdoor",
        "groups": [{"key": "a", "name": "Group A"}],
        "rooms": [
            {
                "key": "office",
                "name": "Office",
                "group": "a",
                "climate_entity": "climate.office",
                "temperature_sensors": ["sensor.office"],
            }
        ],
    }


async def _menu(hass: HomeAssistant, answers: dict | None = None):
    """An entry that is stored but not running, and its options menu."""
    entry = MockConfigEntry(
        domain=DOMAIN, version=2, options={ANSWERS: answers or _answers()}
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["essentials", "rooms", "groups", "advanced"]
    return entry, result["flow_id"]


async def _go(hass: HomeAssistant, flow_id: str, step: str):
    return await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": step}
    )


async def _send(hass: HomeAssistant, flow_id: str, data: dict):
    return await hass.config_entries.options.async_configure(flow_id, data)


# -- the sensors -----------------------------------------------------------


async def test_the_outdoor_sensor_can_be_changed(hass: HomeAssistant) -> None:
    _, flow_id = await _menu(hass)
    result = await _go(hass, flow_id, "essentials")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "essentials"

    result = await _send(hass, flow_id, {"outdoor_sensor": "sensor.weather_station"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][ANSWERS]["outdoor_sensor"] == "sensor.weather_station"
    assert result["data"][ANSWERS]["rooms"] == _answers()["rooms"], (
        "changing one answer must not disturb the others"
    )


# -- rooms -----------------------------------------------------------------


async def test_a_room_can_be_added(hass: HomeAssistant) -> None:
    _, flow_id = await _menu(hass)
    result = await _go(hass, flow_id, "rooms")
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["edit_room", "add_room"]

    result = await _go(hass, flow_id, "add_room")
    assert result["step_id"] == "add_room"
    assert not any(str(key) == "remove" for key in result["data_schema"].schema), (
        "there is nothing to remove from a room that does not exist yet"
    )

    result = await _send(
        hass,
        flow_id,
        {
            "key": "Living Room",
            "name": "Living room",
            "group": "a",
            "climate_entity": "climate.livingroom",
            "temperature_sensors": ["sensor.livingroom"],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    rooms = result["data"][ANSWERS]["rooms"]
    assert [room["key"] for room in rooms] == ["office", "living_room"], (
        "the key is stored as a slug, whatever was typed"
    )


async def test_a_room_can_be_changed(hass: HomeAssistant) -> None:
    _, flow_id = await _menu(hass)
    await _go(hass, flow_id, "rooms")
    result = await _go(hass, flow_id, "edit_room")
    assert result["step_id"] == "edit_room"

    result = await _send(hass, flow_id, {"which": "office"})
    assert result["step_id"] == "add_room"
    assert any(str(key) == "remove" for key in result["data_schema"].schema)

    result = await _send(
        hass,
        flow_id,
        {
            "key": "office",
            "name": "Study",
            "group": "a",
            "climate_entity": "climate.office",
            "temperature_sensors": ["sensor.office"],
            "remove": False,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    rooms = result["data"][ANSWERS]["rooms"]
    assert len(rooms) == 1, "an edit replaces the room rather than adding one"
    assert rooms[0]["name"] == "Study"


async def test_a_room_can_be_removed(hass: HomeAssistant) -> None:
    answers = _answers()
    answers["rooms"].append(
        {
            "key": "bedroom",
            "name": "Bedroom",
            "group": "a",
            "climate_entity": "climate.bedroom",
            "temperature_sensors": ["sensor.bedroom"],
        }
    )
    _, flow_id = await _menu(hass, answers)
    await _go(hass, flow_id, "rooms")
    await _go(hass, flow_id, "edit_room")
    await _send(hass, flow_id, {"which": "bedroom"})

    result = await _send(hass, flow_id, {"remove": True})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert [room["key"] for room in result["data"][ANSWERS]["rooms"]] == ["office"]


async def test_changing_a_rooms_key_does_not_leave_the_old_one_behind(
    hass: HomeAssistant,
) -> None:
    _, flow_id = await _menu(hass)
    await _go(hass, flow_id, "rooms")
    await _go(hass, flow_id, "edit_room")
    await _send(hass, flow_id, {"which": "office"})

    result = await _send(
        hass,
        flow_id,
        {
            "key": "study",
            "name": "Study",
            "group": "a",
            "climate_entity": "climate.office",
            "temperature_sensors": ["sensor.office"],
            "remove": False,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert [room["key"] for room in result["data"][ANSWERS]["rooms"]] == ["study"]


async def test_a_room_missing_a_required_field_is_refused(hass: HomeAssistant) -> None:
    _, flow_id = await _menu(hass)
    await _go(hass, flow_id, "rooms")
    await _go(hass, flow_id, "add_room")

    result = await _send(hass, flow_id, {"key": "bedroom", "name": "Bedroom"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "add_room"
    assert result["errors"] == {"base": "invalid_answer"}
    assert "required" in result["description_placeholders"]["problems"]


async def test_a_room_key_that_is_not_a_slug_is_refused(hass: HomeAssistant) -> None:
    _, flow_id = await _menu(hass)
    await _go(hass, flow_id, "rooms")
    await _go(hass, flow_id, "add_room")

    result = await _send(
        hass,
        flow_id,
        {
            "key": "bed/room",
            "name": "Bedroom",
            "group": "a",
            "climate_entity": "climate.bedroom",
            "temperature_sensors": ["sensor.bedroom"],
        },
    )
    assert result["errors"] == {"base": "invalid_answer"}
    assert "letters, digits and underscores" in result["description_placeholders"]["problems"]


# -- outdoor units ---------------------------------------------------------


async def test_adding_an_outdoor_unit_asks_for_its_first_room(hass: HomeAssistant) -> None:
    """A unit nobody is on is not a valid configuration, so the unit and its
    first room are saved together -- the order setup asks in."""
    entry, flow_id = await _menu(hass)
    result = await _go(hass, flow_id, "groups")
    assert result["menu_options"] == ["edit_group", "add_group"]
    await _go(hass, flow_id, "add_group")

    result = await _send(hass, flow_id, {"key": "b", "name": "Group B"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "add_room"
    assert not result.get("errors")
    assert _defaults(result)["group"] == "b", "the new unit is already chosen"
    assert entry.options[ANSWERS] == _answers(), "nothing is saved until the room is"

    result = await _send(
        hass,
        flow_id,
        {
            "key": "bedroom",
            "name": "Bedroom",
            "group": "b",
            "climate_entity": "climate.bedroom",
            "temperature_sensors": ["sensor.bedroom"],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    saved = result["data"][ANSWERS]
    assert [group["key"] for group in saved["groups"]] == ["a", "b"]
    assert [(room["key"], room["group"]) for room in saved["rooms"]] == [
        ("office", "a"),
        ("bedroom", "b"),
    ]


async def test_an_outdoor_unit_can_be_renamed(hass: HomeAssistant) -> None:
    _, flow_id = await _menu(hass)
    await _go(hass, flow_id, "groups")
    result = await _go(hass, flow_id, "edit_group")
    assert result["step_id"] == "edit_group"
    await _send(hass, flow_id, {"which": "a"})

    result = await _send(hass, flow_id, {"key": "a", "name": "Upstairs", "remove": False})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][ANSWERS]["groups"] == [{"key": "a", "name": "Upstairs"}]


async def test_removing_a_unit_that_still_has_rooms_is_refused(hass: HomeAssistant) -> None:
    """The whole configuration is validated before any of it is kept, so a
    change that leaves a room on a unit that no longer exists goes nowhere."""
    entry, flow_id = await _menu(hass)
    await _go(hass, flow_id, "groups")
    await _go(hass, flow_id, "edit_group")
    await _send(hass, flow_id, {"which": "a"})

    result = await _send(hass, flow_id, {"remove": True})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_config"}
    assert result["description_placeholders"]["problems"]
    assert entry.options[ANSWERS] == _answers(), "nothing was saved"


async def test_with_nothing_to_edit_only_adding_is_offered(hass: HomeAssistant) -> None:
    answers = _answers()
    answers["rooms"] = []
    _, flow_id = await _menu(hass, answers)
    result = await _go(hass, flow_id, "rooms")
    assert result["menu_options"] == ["add_room"]


# -- everything that has a default -----------------------------------------


async def _tune(hass: HomeAssistant, flow_id: str, spec: dict, question_id: str):
    """Open the Advanced section holding this question."""
    section = next(
        s for s in spec["sections"] if any(q["id"] == question_id for q in s["questions"])
    )
    result = await _go(hass, flow_id, "advanced")
    assert result["step_id"] == "advanced"
    result = await _send(hass, flow_id, {"section": section["title"]})
    assert result["step_id"] == "tune"
    assert result["description_placeholders"]["section"] == section["title"]
    return result


def _defaults(result) -> dict:
    """What the form would submit if nothing on it were touched."""
    return {
        str(key): key.default()
        for key in result["data_schema"].schema
        if getattr(key, "default", None) is not None and callable(key.default)
        and not isinstance(key.default(), type(None))
        and key.default.__class__.__name__ != "Undefined"
    }


async def test_a_default_can_be_overridden_and_put_back(hass: HomeAssistant) -> None:
    spec = configuration.load_spec()
    entry, flow_id = await _menu(hass)
    result = await _tune(hass, flow_id, spec, "tick_seconds")
    untouched = _defaults(result)
    shipped = untouched["tick_seconds"]

    result = await _send(hass, flow_id, {**untouched, "tick_seconds": shipped + 30})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][ANSWERS]["tick_seconds"] == shipped + 30

    # And back: an answer equal to the shipped default stops being stored, so
    # a later release that improves the default reaches this installation.
    hass.config_entries.async_update_entry(entry, options=result["data"])
    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    result = await _tune(hass, flow_id, spec, "tick_seconds")
    result = await _send(hass, flow_id, {**_defaults(result), "tick_seconds": shipped})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "tick_seconds" not in result["data"][ANSWERS]


async def test_unparseable_yaml_in_an_advanced_field_is_refused(hass: HomeAssistant) -> None:
    spec = configuration.load_spec()
    question = next(
        q
        for s in spec["sections"]
        for q in s["questions"]
        if q.get("type") in ("curve", "pair")
    )
    _, flow_id = await _menu(hass)
    result = await _tune(hass, flow_id, spec, question["id"])

    result = await _send(hass, flow_id, {**_defaults(result), question["id"]: "[1, 2"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "tune"
    assert result["errors"] == {"base": "invalid_answer"}
    assert result["description_placeholders"]["problems"]


async def test_a_choice_is_offered_as_a_list_and_stored(hass: HomeAssistant) -> None:
    spec = configuration.load_spec()
    _, flow_id = await _menu(hass)
    result = await _tune(hass, flow_id, spec, "season")
    untouched = _defaults(result)
    other = next(option for option in ("heat", "cool", "auto") if option != untouched["season"])

    result = await _send(hass, flow_id, {**untouched, "season": other})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][ANSWERS]["season"] == other


async def test_clearing_an_advanced_field_goes_back_to_the_default(
    hass: HomeAssistant,
) -> None:
    spec = configuration.load_spec()
    answers = {**_answers(), "telemetry_file": "elsewhere.jsonl"}
    _, flow_id = await _menu(hass, answers)
    result = await _tune(hass, flow_id, spec, "telemetry_file")
    untouched = _defaults(result)
    assert untouched["telemetry_file"] == "elsewhere.jsonl", "the override is what is shown"

    result = await _send(hass, flow_id, {**untouched, "telemetry_file": "  "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "telemetry_file" not in result["data"][ANSWERS]


async def test_several_schedule_owners_round_trip(hass: HomeAssistant) -> None:
    """Typed comma separated, stored as a list, shown comma separated again."""
    entry, flow_id = await _menu(hass)
    await _go(hass, flow_id, "rooms")
    await _go(hass, flow_id, "edit_room")
    await _send(hass, flow_id, {"which": "office"})
    result = await _send(
        hass,
        flow_id,
        {
            "key": "office",
            "name": "Office",
            "group": "a",
            "climate_entity": "climate.office",
            "temperature_sensors": ["sensor.office"],
            "owner": "Alex, Sam",
            "remove": False,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    room = result["data"][ANSWERS]["rooms"][0]
    assert room["owner"] == ["Alex", "Sam"]

    hass.config_entries.async_update_entry(entry, options=result["data"])
    result = await hass.config_entries.options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    await _go(hass, flow_id, "rooms")
    await _go(hass, flow_id, "edit_room")
    result = await _send(hass, flow_id, {"which": "office"})
    assert _defaults(result)["owner"] == "Alex, Sam"


async def test_a_room_can_be_left_without_temperature_sensors(
    hass: HomeAssistant,
) -> None:
    """Emptying the list is an answer: the room falls back to the indoor
    unit's own sensor. It is stored as an empty list, because the loader
    treats a missing key as an error rather than defaulting it."""
    _, flow_id = await _menu(hass)
    await _go(hass, flow_id, "rooms")
    await _go(hass, flow_id, "edit_room")
    await _send(hass, flow_id, {"which": "office"})
    result = await _send(
        hass,
        flow_id,
        {
            "key": "office",
            "name": "Office",
            "group": "a",
            "climate_entity": "climate.office",
            "temperature_sensors": [],
            "remove": False,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][ANSWERS]["rooms"][0]["temperature_sensors"] == []


async def test_the_cool_down_settings_are_under_advanced(hass: HomeAssistant) -> None:
    spec = configuration.load_spec()
    _, flow_id = await _menu(hass)
    result = await _tune(hass, flow_id, spec, "cooldown_days")
    assert result["description_placeholders"]["section"] == "Feedback"
    untouched = _defaults(result)
    assert untouched["cooldown_days"] == 7
    assert untouched["cooldown_min_hours"] == 6

    result = await _send(hass, flow_id, {**untouched, "cooldown_min_hours": 12})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][ANSWERS]["cooldown_min_hours"] == 12
    assert "cooldown_days" not in result["data"][ANSWERS], "a default is not stored"
