"""Setting the entry up, and the services, against a real Home Assistant.

The services are registered by ``async_setup`` and outlive the entry, so the
interesting cases are the ones either side of it being loaded: they must
exist before there is an entry, act on it while it runs, and say why they did
nothing once it has gone.
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.exceptions import ServiceValidationError  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
)

from custom_components.multisplit import configuration  # noqa: E402
from custom_components.multisplit.const import DOMAIN  # noqa: E402
from custom_components.multisplit.coordinator import (  # noqa: E402
    MultisplitCoordinator,
)

SERVICES = {
    "reload",
    "explain",
    "set_room_target",
    "clear_override",
    "resume_schedule",
    "set_schedule",
    "set_away",
    "export_config",
    "import_config",
    "room_report",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
def no_card():
    """The schedule card needs the frontend and an HTTP server; neither is
    what these tests are about."""
    with patch("custom_components.multisplit._async_register_card"):
        yield


@pytest.fixture(autouse=True)
def config_dir(hass: HomeAssistant, tmp_path):
    """Telemetry and stored state go under the configuration directory, so
    give each test its own."""
    hass.config.config_dir = str(tmp_path)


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


async def _loaded_entry(hass: HomeAssistant) -> MockConfigEntry:
    hass.states.async_set("sensor.outdoor", "8.0")
    hass.states.async_set("sensor.office", "19.5")
    entry = MockConfigEntry(
        domain=DOMAIN, version=2, options={configuration.ANSWERS: _answers()}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_the_services_exist_before_there_is_an_entry(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    assert set(hass.services.async_services_for_domain(DOMAIN)) == SERVICES


async def test_a_service_says_why_when_nothing_is_running(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    with pytest.raises(ServiceValidationError, match="not running"):
        await hass.services.async_call(
            DOMAIN, "set_away", {"away": True}, blocking=True
        )
    with pytest.raises(ServiceValidationError, match="not running"):
        await hass.services.async_call(
            DOMAIN, "clear_override", {"room": "office"}, blocking=True
        )
    with pytest.raises(ServiceValidationError, match="not running"):
        await hass.services.async_call(
            DOMAIN, "explain", {}, blocking=True, return_response=True
        )


async def test_setup_keeps_the_coordinator_on_the_entry(hass: HomeAssistant) -> None:
    entry = await _loaded_entry(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert isinstance(entry.runtime_data, MultisplitCoordinator)
    assert DOMAIN not in hass.data, "runtime state belongs on the entry"


async def test_the_services_act_on_the_loaded_entry(hass: HomeAssistant) -> None:
    entry = await _loaded_entry(hass)

    report = await hass.services.async_call(
        DOMAIN, "explain", {}, blocking=True, return_response=True
    )
    assert "office" in report["rooms"]

    await hass.services.async_call(DOMAIN, "set_away", {"away": True}, blocking=True)
    assert entry.runtime_data.away is True


async def test_the_services_outlive_the_entry(hass: HomeAssistant) -> None:
    entry = await _loaded_entry(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.NOT_LOADED
    assert set(hass.services.async_services_for_domain(DOMAIN)) == SERVICES
    with pytest.raises(ServiceValidationError, match="not running"):
        await hass.services.async_call(
            DOMAIN, "set_away", {"away": True}, blocking=True
        )


async def test_the_away_switch_keeps_its_name_and_id(hass: HomeAssistant) -> None:
    """It is on no device, so `has_entity_name` must not change what it is
    called -- dashboards and people's automations already refer to it."""
    entry = await _loaded_entry(hass)

    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{entry.entry_id}:away"
    )
    assert entity_id == "switch.multi_split_away"
    state = hass.states.get(entity_id)
    assert state.name == "Multi-split away"
    assert state.attributes["multisplit_away"] is True


# -- what it learns about a room -------------------------------------------


def _cooldown_entity(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}:office:cooldown"
    )
    assert entity_id is not None
    return entity_id


async def _rest(hass: HomeAssistant, entry: MockConfigEntry, freezer, *, hours: float,
                start: float, per_hour: float, unit: str = "off") -> float:
    """Let the office sit with its unit in `unit`, losing `per_hour` degrees an hour."""
    from homeassistant.components.climate import ClimateEntityFeature

    steps = int(hours * 12)
    temperature = start
    for step in range(steps + 1):
        temperature = start - per_hour * step / 12
        hass.states.async_set(
            "climate.office",
            unit,
            {"supported_features": ClimateEntityFeature.TARGET_TEMPERATURE, "temperature": 20},
        )
        hass.states.async_set("sensor.outdoor", "8.0", {"step": step})
        hass.states.async_set("sensor.office", f"{temperature:.3f}")
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        freezer.tick(300)
    return temperature


async def test_a_room_has_a_cool_down_sensor_that_starts_unknown(hass: HomeAssistant) -> None:
    entry = await _loaded_entry(hass)
    state = hass.states.get(_cooldown_entity(hass, entry))
    assert state.state == "unknown"
    assert state.attributes["hours_observed"] == 0
    assert state.attributes["hours_needed"] == 6
    assert state.attributes["unit_of_measurement"] == "°C/h"


async def test_the_cool_down_rate_is_learned_while_the_unit_is_off(
    hass: HomeAssistant, freezer
) -> None:
    entry = await _loaded_entry(hass)
    entity_id = _cooldown_entity(hass, entry)

    # Too little to say anything yet.
    await _rest(hass, entry, freezer, hours=2, start=20.0, per_hour=0.4)
    assert hass.states.get(entity_id).state == "unknown"
    assert hass.states.get(entity_id).attributes["resting_now"] is True

    await _rest(hass, entry, freezer, hours=6, start=19.2, per_hour=0.4)
    state = hass.states.get(entity_id)
    assert float(state.state) == pytest.approx(0.4, abs=0.02)
    assert state.attributes["hours_observed"] == pytest.approx(8, abs=0.3)
    assert state.attributes["unit"] == "off"
    # 0.4 an hour at roughly ten degrees above an outdoor 8.
    assert state.attributes["per_degree_above_outdoor"] == pytest.approx(0.04, abs=0.01)
    assert state.attributes["time_constant_hours"] == pytest.approx(25, abs=5)

    # The cycle record says what the unit was really doing, which the plan
    # alone cannot in shadow mode.
    assert entry.runtime_data.telemetry.recent[-1]["rooms"]["office"]["unit"] == "off"


async def test_time_with_the_unit_running_is_not_cool_down(
    hass: HomeAssistant, freezer
) -> None:
    """Shadow mode is the default, so the unit is being driven by something
    else. What counts is what it was seen doing, not what the plan wanted."""
    entry = await _loaded_entry(hass)
    await _rest(hass, entry, freezer, hours=8, start=20.0, per_hour=0.4, unit="heat")
    state = hass.states.get(_cooldown_entity(hass, entry))
    assert state.state == "unknown"
    assert state.attributes["hours_observed"] == 0
    assert state.attributes["resting_now"] is False


async def test_what_was_learned_survives_a_reload(hass: HomeAssistant, freezer) -> None:
    entry = await _loaded_entry(hass)
    await _rest(hass, entry, freezer, hours=8, start=20.0, per_hour=0.4)
    learned = entry.runtime_data.cooldown["office"].hours
    assert learned > 7

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.runtime_data.cooldown["office"].hours == pytest.approx(learned, rel=0.01)
    assert float(hass.states.get(_cooldown_entity(hass, entry)).state) == pytest.approx(
        0.4, abs=0.02
    )


# -- the report, as a service ----------------------------------------------


def _telemetry(path, *, start, tau: float = 40.0) -> None:
    """A day for the office: six hours heating from 18 to 21, twelve resting
    with a known time constant. Ten minutes between records."""
    import json
    import math
    from datetime import timedelta

    def record(at, measured, unit):
        return {
            "at": at.isoformat(),
            "outdoor": 5.0,
            "applied": False,
            "rooms": {
                "office": {
                    "mode": None,
                    "unit": unit,
                    "measured": measured,
                    "stale": False,
                    "source": "sensor.office",
                    "intent": [20.0, 22.0],
                    "unserved_minutes": 0,
                    "window": False,
                }
            },
        }

    lines = []
    for index in range(36):
        lines.append(record(start + timedelta(minutes=10 * index), 18 + 3 * index / 36, "heat"))
    rest = start + timedelta(hours=6)
    for index in range(73):
        lines.append(
            record(
                rest + timedelta(minutes=10 * index),
                5 + 16 * math.exp(-(index / 6) / tau),
                "off",
            )
        )
    path.write_text(
        "\n".join(json.dumps(line) for line in lines) + "\n{half a line", encoding="utf-8"
    )


async def test_the_room_report_reads_the_telemetry_file(hass: HomeAssistant, tmp_path) -> None:
    from homeassistant.util import dt as dt_util

    await _loaded_entry(hass)
    start = dt_util.utcnow() - timedelta(days=2)
    _telemetry(tmp_path / "multisplit-telemetry.jsonl", start=start)

    report = await hass.services.async_call(
        DOMAIN, "room_report", {}, blocking=True, return_response=True
    )
    assert report["files"] == ["multisplit-telemetry.jsonl"]
    assert report["records"] >= 109
    office = next(room for room in report["rooms"] if room["room"] == "office")
    assert office["heating_percent"] == pytest.approx(100 * 6 / 18, abs=1)
    assert office["warm_up_per_hour"] == pytest.approx(0.5, abs=0.02)
    assert office["time_constant_hours"] == pytest.approx(40, rel=0.03)
    assert office["resting_hours"] == pytest.approx(12, abs=0.2)
    assert any("could not be read" in note for note in report["notes"])
    # What the card needs beyond the figures: what to call the room, and how
    # much resting time a cool-down figure is waiting for.
    assert office["name"] == "Office"
    assert report["resting_hours_needed"] == 6


async def test_the_room_report_takes_a_range_and_a_room(hass: HomeAssistant, tmp_path) -> None:
    from homeassistant.util import dt as dt_util

    await _loaded_entry(hass)
    start = dt_util.utcnow() - timedelta(days=2)
    _telemetry(tmp_path / "multisplit-telemetry.jsonl", start=start)

    # Only the resting half, and under the six hours a cool-down figure needs
    # once cut down to its last four.
    report = await hass.services.async_call(
        DOMAIN,
        "room_report",
        {"room": "office", "since": start + timedelta(hours=14), "until": start + timedelta(hours=18)},
        blocking=True,
        return_response=True,
    )
    (office,) = report["rooms"]
    assert office["heating_percent"] == 0.0
    assert office["resting_hours"] == pytest.approx(4, abs=0.3)
    assert office["cool_down_per_hour"] is None, "too little behind it to show"
    assert any("no cool-down figure is shown" in note for note in report["notes"])

    # Nothing that recent.
    report = await hass.services.async_call(
        DOMAIN, "room_report", {"days": 1}, blocking=True, return_response=True
    )
    assert report["records"] == 0
    assert report["rooms"] == []
    assert "No records fall in that range." in report["notes"]

    with pytest.raises(ServiceValidationError, match="later than the start"):
        await hass.services.async_call(
            DOMAIN,
            "room_report",
            {"since": start + timedelta(hours=5), "until": start},
            blocking=True,
            return_response=True,
        )
    with pytest.raises(Exception, match="unknown room"):
        await hass.services.async_call(
            DOMAIN, "room_report", {"room": "nowhere"}, blocking=True, return_response=True
        )


async def test_the_room_report_reads_the_rotated_file_first(hass: HomeAssistant, tmp_path) -> None:
    from homeassistant.util import dt as dt_util

    await _loaded_entry(hass)
    start = dt_util.utcnow() - timedelta(days=5)
    _telemetry(tmp_path / "multisplit-telemetry.jsonl.1", start=start)
    _telemetry(tmp_path / "multisplit-telemetry.jsonl", start=start + timedelta(days=2))

    report = await hass.services.async_call(
        DOMAIN, "room_report", {"room": "office"}, blocking=True, return_response=True
    )
    assert report["files"] == ["multisplit-telemetry.jsonl.1", "multisplit-telemetry.jsonl"]
    assert report["rooms"][0]["resting_hours"] == pytest.approx(24, abs=0.5)
    assert report["rooms"][0]["time_constant_hours"] == pytest.approx(40, rel=0.03)
