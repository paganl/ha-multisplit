"""The reconciler against climate entities that are not the reference ones.

Everything it does goes through Home Assistant's own climate services, so it
is not tied to a make of heat pump -- but units differ in what they can be
set to and in how they take a mode, and both differences used to end in the
same command being written every interval for ever.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.components.climate import ClimateEntityFeature  # noqa: E402
from homeassistant.core import HomeAssistant, State  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    async_mock_service,
)

from custom_components.multisplit import configuration  # noqa: E402
from custom_components.multisplit.reconciler import (  # noqa: E402
    Reconciler,
    fit_setpoint,
)

ENTITY = "climate.office"
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


def _config():
    return configuration.build(
        configuration.load_spec(),
        {
            "outdoor_sensor": "sensor.outdoor",
            "groups": [{"key": "a", "name": "Group A"}],
            "rooms": [
                {
                    "key": "office",
                    "name": "Office",
                    "group": "a",
                    "climate_entity": ENTITY,
                    "temperature_sensors": [],
                }
            ],
        },
    )


def _unit(hass: HomeAssistant, mode: str, setpoint: float, **attributes) -> None:
    hass.states.async_set(
        ENTITY,
        mode,
        {
            "supported_features": ClimateEntityFeature.TARGET_TEMPERATURE,
            "temperature": setpoint,
            **attributes,
        },
    )


def _plan(mode: str | None, target: float):
    return SimpleNamespace(
        rooms=(SimpleNamespace(room="office", mode=mode, target=target, because="test"),)
    )


def _state(**attributes) -> State:
    return State(ENTITY, "heat", attributes)


# -- what a unit can be set to ---------------------------------------------


@pytest.mark.parametrize(
    ("attributes", "asked", "given"),
    [
        ({}, 20.3, 20.3),  # a unit that says nothing is asked for what was planned
        ({"target_temp_step": 0.5}, 20.5, 20.5),
        ({"target_temp_step": 0.5}, 20.3, 20.5),
        ({"target_temp_step": 1}, 20.4, 20),
        ({"target_temp_step": 1}, 20.5, 21),
        ({"target_temp_step": 1}, 21.5, 22),  # half a step always rounds up
        ({"target_temp_step": 0.1}, 20.3, 20.3),
        ({"target_temp_step": 0}, 20.3, 20.3),  # nonsense is ignored
        ({"target_temp_step": "unknown"}, 20.3, 20.3),
        ({"min_temp": 18, "max_temp": 30}, 16, 18),
        ({"min_temp": 18, "max_temp": 30}, 31, 30),
        ({"target_temp_step": 1, "min_temp": 17.5}, 17.2, 17.5),
    ],
)
def test_a_setpoint_is_fitted_to_the_unit(attributes, asked, given) -> None:
    assert fit_setpoint(_state(**attributes), asked) == pytest.approx(given)


async def test_a_whole_degree_unit_is_not_rewritten_for_ever(hass: HomeAssistant) -> None:
    """Asked for 20.5, a unit that takes whole degrees settles at 21. That is
    the plan carried out, not a difference to correct."""
    calls = async_mock_service(hass, "climate", "set_temperature")
    reconciler = Reconciler(hass, _config())
    _unit(hass, "heat", 19, target_temp_step=1)

    actions = await reconciler.apply(_plan("heat", 20.5), NOW)
    assert calls[-1].data["temperature"] == 21
    assert "nearest this unit takes to 20.5°" in actions[0]

    _unit(hass, "heat", 21, target_temp_step=1)
    assert reconciler.would_do(_plan("heat", 20.5)) == ()
    assert await reconciler.apply(_plan("heat", 20.5), NOW + timedelta(hours=1)) == ()
    assert len(calls) == 1


async def test_a_unit_is_not_asked_for_less_than_its_minimum(hass: HomeAssistant) -> None:
    calls = async_mock_service(hass, "climate", "set_temperature")
    reconciler = Reconciler(hass, _config())
    _unit(hass, "off", 20, min_temp=18, max_temp=30)

    await reconciler.apply(_plan("heat", 16), NOW)
    assert calls[-1].data["temperature"] == 18


# -- how a unit takes a mode -----------------------------------------------


async def test_mode_and_setpoint_go_in_one_call(hass: HomeAssistant) -> None:
    set_temperature = async_mock_service(hass, "climate", "set_temperature")
    set_mode = async_mock_service(hass, "climate", "set_hvac_mode")
    reconciler = Reconciler(hass, _config())
    _unit(hass, "cool", 24)

    await reconciler.apply(_plan("heat", 21), NOW)
    assert set_temperature[-1].data["hvac_mode"] == "heat"
    assert set_temperature[-1].data["temperature"] == 21

    # The unit did as it was told, so nothing more is sent and nothing is
    # concluded about it.
    _unit(hass, "heat", 21)
    assert await reconciler.apply(_plan("heat", 21), NOW + timedelta(hours=1)) == ()
    assert len(set_temperature) == 1
    assert set_mode == []


async def test_a_unit_that_ignores_the_mode_is_sent_it_separately(
    hass: HomeAssistant,
) -> None:
    set_temperature = async_mock_service(hass, "climate", "set_temperature")
    set_mode = async_mock_service(hass, "climate", "set_hvac_mode")
    reconciler = Reconciler(hass, _config())
    _unit(hass, "cool", 24)

    await reconciler.apply(_plan("heat", 21), NOW)
    assert set_mode == []

    # The setpoint arrived; the mode did not.
    _unit(hass, "cool", 21)
    later = NOW + timedelta(hours=1)
    await reconciler.apply(_plan("heat", 21), later)
    assert len(set_temperature) == 2
    assert [call.data["hvac_mode"] for call in set_mode] == ["heat"]

    # And it is remembered: the next change of mode needs no failed attempt.
    _unit(hass, "heat", 21)
    await reconciler.apply(_plan("cool", 24), later + timedelta(hours=1))
    assert [call.data["hvac_mode"] for call in set_mode] == ["heat", "cool"]


async def test_a_slow_unit_is_not_mistaken_for_one_that_ignores_the_mode(
    hass: HomeAssistant,
) -> None:
    """Inside the write interval nothing is written and nothing is concluded:
    a unit whose state arrives in two halves gets the time to finish."""
    async_mock_service(hass, "climate", "set_temperature")
    set_mode = async_mock_service(hass, "climate", "set_hvac_mode")
    reconciler = Reconciler(hass, _config())
    _unit(hass, "cool", 24)
    await reconciler.apply(_plan("heat", 21), NOW)

    _unit(hass, "cool", 21)
    actions = await reconciler.apply(_plan("heat", 21), NOW + timedelta(seconds=1))
    assert "holding off" in actions[0]

    _unit(hass, "heat", 21)
    await reconciler.apply(_plan("heat", 21), NOW + timedelta(hours=1))
    _unit(hass, "heat", 21)
    await reconciler.apply(_plan("cool", 24), NOW + timedelta(hours=2))
    assert set_mode == [], "it took the mode in one call after all"


async def test_off_is_one_call_and_needs_no_setpoint(hass: HomeAssistant) -> None:
    set_temperature = async_mock_service(hass, "climate", "set_temperature")
    set_mode = async_mock_service(hass, "climate", "set_hvac_mode")
    reconciler = Reconciler(hass, _config())
    _unit(hass, "heat", 21)

    await reconciler.apply(_plan(None, 21), NOW)
    assert set_temperature == []
    assert [call.data["hvac_mode"] for call in set_mode] == ["off"]

    _unit(hass, "off", 5)
    assert await reconciler.apply(_plan(None, 21), NOW + timedelta(hours=1)) == ()
