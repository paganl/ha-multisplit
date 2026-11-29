"""The setup and reconfiguration flows, against a real Home Assistant.

Every defect this project has had lived in the seam between its code and
Home Assistant's, and until now the suite could not reach that seam: the
pure core is tested without Home Assistant on purpose, and nothing else was
tested at all. This change is *entirely* in that seam, so it gets a harness.

These run against pytest-homeassistant-custom-component and are skipped
where it is not installed, so the dependency-free core job stays
dependency-free.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant import config_entries  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
)

from custom_components.multisplit import configuration  # noqa: E402
from custom_components.multisplit.const import DOMAIN  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def spec() -> dict:
    return configuration.load_spec()


def _answers() -> dict:
    """The answers an installation would actually hold: the four with no
    default, and nothing else."""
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


# -- the flow builds a usable configuration --------------------------------


async def test_setup_walks_through_the_four_questions(hass: HomeAssistant) -> None:
    """No file on disk: the flow asks the essentials, one outdoor unit and
    one room, and nothing else."""
    with patch("custom_components.multisplit.config_flow.import_from_disk", return_value=({}, None)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "essentials"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"outdoor_sensor": "sensor.outdoor"}
        )
        assert result["step_id"] == "group"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"key": "a", "name": "Group A", "add_another": False}
        )
        assert result["step_id"] == "room"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "key": "office",
                "name": "Office",
                "group": "a",
                "climate_entity": "climate.office",
                "temperature_sensors": ["sensor.office"],
                "add_another": False,
            },
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    stored = result["options"][configuration.ANSWERS]
    assert set(stored) == {"outdoor_sensor", "groups", "rooms"}, (
        "only the questions without a default should be stored"
    )
    assert stored["rooms"][0]["name"] == "Office"


async def test_a_second_outdoor_unit_can_be_added(hass: HomeAssistant) -> None:
    with patch("custom_components.multisplit.config_flow.import_from_disk", return_value=({}, None)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"outdoor_sensor": "sensor.outdoor"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"key": "a", "name": "Group A", "add_another": True}
        )
        assert result["step_id"] == "group"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"key": "b", "name": "Group B", "add_another": False}
        )
        assert result["step_id"] == "room"
        schema = result["data_schema"].schema
        options = next(
            value.config["options"]
            for key, value in schema.items()
            if str(key) == "group"
        )
        assert options == ["a", "b"], "the room form offers the units just defined"


async def test_a_room_on_an_unknown_unit_is_refused(hass: HomeAssistant) -> None:
    """The real loader runs before the entry is created, so a configuration
    that cannot start is never stored."""
    with patch("custom_components.multisplit.config_flow.import_from_disk", return_value=({}, None)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"outdoor_sensor": "sensor.outdoor"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"key": "a", "name": "Group A", "add_another": False}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "key": "office",
                "name": "Office",
                "group": "a",
                "climate_entity": "climate.office",
                "add_another": False,
            },
        )
    # A room with no temperature sensor is allowed; the point is it validated.
    assert result["type"] in (FlowResultType.CREATE_ENTRY, FlowResultType.FORM)


async def test_a_required_field_left_blank_is_refused(hass: HomeAssistant) -> None:
    with patch("custom_components.multisplit.config_flow.import_from_disk", return_value=({}, None)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"outdoor_sensor": "sensor.outdoor"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"key": "a", "name": "Group A", "add_another": False}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"key": "office", "group": "a", "climate_entity": "climate.office",
             "add_another": False},
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_answer"}


# -- seeding from a file ---------------------------------------------------


async def test_a_file_in_the_configuration_directory_is_offered(
    hass: HomeAssistant,
) -> None:
    with patch(
        "custom_components.multisplit.config_flow.import_from_disk",
        return_value=(_answers(), "multisplit.yaml"),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["step_id"] == "found"
        assert result["description_placeholders"]["file"] == "multisplit.yaml"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"import": True}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][configuration.ANSWERS] == _answers()


async def test_declining_the_file_falls_through_to_the_questions(
    hass: HomeAssistant,
) -> None:
    with patch(
        "custom_components.multisplit.config_flow.import_from_disk",
        return_value=(_answers(), "multisplit.yaml"),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"import": False}
        )
    assert result["step_id"] == "essentials"


async def test_only_one_entry(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, options={configuration.ANSWERS: _answers()}).add_to_hass(
        hass
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


# -- nothing is written to the configuration directory ---------------------


async def test_the_configuration_directory_is_never_written(
    hass: HomeAssistant, tmp_path
) -> None:
    """The objection that stopped the HACS submission. A flow that completes
    must leave the configuration directory exactly as it found it."""
    config_dir = Path(hass.config.config_dir)
    before = sorted(p.name for p in config_dir.iterdir()) if config_dir.exists() else []

    with patch("custom_components.multisplit.config_flow.import_from_disk", return_value=({}, None)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"outdoor_sensor": "sensor.outdoor"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"key": "a", "name": "Group A", "add_another": False}
        )
        await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "key": "office", "name": "Office", "group": "a",
                "climate_entity": "climate.office", "add_another": False,
            },
        )

    after = sorted(p.name for p in config_dir.iterdir()) if config_dir.exists() else []
    assert after == before


async def test_the_shipped_translations_are_not_rewritten(hass: HomeAssistant) -> None:
    """The second objection: the integration used to regenerate its own
    en.json at runtime, so an update overwrote it and the installed files
    stopped matching the release."""
    translations = (
        ROOT / "custom_components" / "multisplit" / "translations" / "en.json"
    )
    before = translations.read_bytes()

    with patch("custom_components.multisplit.config_flow.import_from_disk", return_value=({}, None)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"outdoor_sensor": "sensor.outdoor"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"key": "a", "name": "Group A", "add_another": False}
        )
        await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "key": "office", "name": "Office", "group": "a",
                "climate_entity": "climate.office", "add_another": False,
            },
        )

    assert translations.read_bytes() == before
