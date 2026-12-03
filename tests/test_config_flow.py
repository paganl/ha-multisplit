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


async def test_a_room_with_no_temperature_sensor_is_allowed(hass: HomeAssistant) -> None:
    """It falls back to the indoor unit's own sensor, and is stored as an
    explicit empty list: the loader treats a missing key as an error."""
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
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][configuration.ANSWERS]["rooms"][0]["temperature_sensors"] == []


async def test_an_outdoor_unit_left_without_rooms_is_refused(hass: HomeAssistant) -> None:
    """The real loader runs before the entry is created, so a configuration
    that cannot start is never stored -- and the flow recovers once it can."""
    office = {
        "name": "Office",
        "climate_entity": "climate.office",
        "temperature_sensors": ["sensor.office"],
    }
    with patch("custom_components.multisplit.config_flow.import_from_disk", return_value=({}, None)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        flow_id = result["flow_id"]
        await hass.config_entries.flow.async_configure(
            flow_id, {"outdoor_sensor": "sensor.outdoor"}
        )
        await hass.config_entries.flow.async_configure(
            flow_id, {"key": "a", "name": "Group A", "add_another": True}
        )
        await hass.config_entries.flow.async_configure(
            flow_id, {"key": "b", "name": "Group B", "add_another": False}
        )
        result = await hass.config_entries.flow.async_configure(
            flow_id, {**office, "key": "office", "group": "a", "add_another": False}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "room"
        assert result["errors"] == {"base": "invalid_config"}
        assert "no rooms are assigned" in result["description_placeholders"]["problems"]

        result = await hass.config_entries.flow.async_configure(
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
    assert len(result["options"][configuration.ANSWERS]["rooms"]) == 2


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


async def test_a_file_that_is_not_valid_is_not_imported(hass: HomeAssistant) -> None:
    """The file is validated through the real loader before an entry is made
    from it; one that would not start says what is wrong instead."""
    incomplete = {key: value for key, value in _answers().items() if key != "outdoor_sensor"}
    broken = _answers()
    broken["rooms"][0]["group"] = "nowhere"

    for found in (incomplete, broken):
        with patch(
            "custom_components.multisplit.config_flow.import_from_disk",
            return_value=(found, "multisplit.yaml"),
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": config_entries.SOURCE_USER}
            )
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {"import": True}
            )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "found"
        assert result["errors"] == {"base": "invalid_config"}
        assert result["description_placeholders"]["summary"]
        hass.config_entries.flow.async_abort(result["flow_id"])


async def test_the_outdoor_sensor_has_to_be_answered(hass: HomeAssistant) -> None:
    with patch("custom_components.multisplit.config_flow.import_from_disk", return_value=({}, None)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "essentials"
        assert result["errors"] == {"base": "required"}

        # And the flow recovers once it is.
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"outdoor_sensor": "sensor.outdoor"}
        )
        assert result["step_id"] == "group"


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


# -- upgrading an installation that is already running ---------------------


async def test_a_v1_entry_imports_what_it_is_already_running_on(
    hass: HomeAssistant,
) -> None:
    """The upgrade path, and the one that touches a working installation.

    A 0.7 entry stored nothing: the file in the configuration directory was
    the configuration. Migration has to find it and import it, with no
    questions asked.
    """
    from custom_components.multisplit import async_migrate_entry

    entry = MockConfigEntry(domain=DOMAIN, version=1, data={}, options={})
    entry.add_to_hass(hass)

    with patch(
        "custom_components.multisplit.import_from_disk",
        return_value=(_answers(), "multisplit.yaml"),
    ):
        assert await async_migrate_entry(hass, entry) is True

    assert entry.version == 2
    assert entry.options[configuration.ANSWERS] == _answers()


async def test_migration_refuses_rather_than_starting_empty(
    hass: HomeAssistant,
) -> None:
    """With the file gone there is nothing to import. Failing the migration
    leaves the entry alone and says so; silently coming up with no rooms
    would stop a house heating without anyone noticing."""
    from custom_components.multisplit import async_migrate_entry

    entry = MockConfigEntry(domain=DOMAIN, version=1, data={}, options={})
    entry.add_to_hass(hass)

    with patch(
        "custom_components.multisplit.import_from_disk", return_value=({}, None)
    ):
        assert await async_migrate_entry(hass, entry) is False

    assert entry.version == 1
    assert configuration.ANSWERS not in (entry.options or {})


async def test_an_already_migrated_entry_is_left_alone(hass: HomeAssistant) -> None:
    from custom_components.multisplit import async_migrate_entry

    entry = MockConfigEntry(
        domain=DOMAIN, version=2, data={}, options={configuration.ANSWERS: _answers()}
    )
    entry.add_to_hass(hass)
    assert await async_migrate_entry(hass, entry) is True
    assert entry.options[configuration.ANSWERS] == _answers()


# -- what the answers actually build ---------------------------------------


def test_the_stored_answers_build_a_working_configuration(spec) -> None:
    """Four answers and the shipped defaults have to produce a configuration
    the real loader accepts -- that is the whole claim of this change."""
    config = configuration.build(spec, _answers())
    assert [room.key for room in config.rooms] == ["office"]
    assert [group.key for group in config.groups] == ["a"]
    assert config.operation.tick.total_seconds() > 0


def test_export_renders_what_import_reads_back(spec) -> None:
    """Round trip through the file format: export, import, same answers."""
    import yaml as _yaml

    from custom_components.multisplit.generate import answers_from_config

    text = configuration.render(spec, _answers())
    assert answers_from_config(spec, _yaml.safe_load(text)) == _answers()
