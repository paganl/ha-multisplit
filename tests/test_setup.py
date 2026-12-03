"""Setting the entry up, and the services, against a real Home Assistant.

The services are registered by ``async_setup`` and outlive the entry, so the
interesting cases are the ones either side of it being loaded: they must
exist before there is an entry, act on it while it runs, and say why they did
nothing once it has gone.
"""

from __future__ import annotations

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
