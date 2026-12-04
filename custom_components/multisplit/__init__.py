"""Multi-split climate control.

The configuration lives in the config entry, as answers to the questions in
spec.yaml. Nothing in this package holds a threshold, a curve, an entity id
or a room name.

A multisplit.yaml in the configuration directory is read once to seed a new
entry and never written; ``multisplit.export_config`` renders the live
configuration back out. See DESIGN-configuration.md.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from pathlib import Path

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import (
    CoreState,
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import (
    ConfigEntryError,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from . import measurement
from .configuration import (
    ANSWERS,
    MissingAnswers,
    answers_of,
    build,
    import_from_disk,
    load_spec,
    render,
)
from .const import (
    ATTR_ROOM,
    ATTR_UNTIL,
    CONFIG_FILE,
    DOMAIN,
    PLATFORMS,
    QUESTIONNAIRE_FILE,
    SERVICE_CLEAR_OVERRIDE,
    SERVICE_EXPLAIN,
    SERVICE_EXPORT_CONFIG,
    SERVICE_IMPORT_CONFIG,
    SERVICE_RESUME_SCHEDULE,
    SERVICE_RELOAD,
    SERVICE_ROOM_REPORT,
    SERVICE_SET_AWAY,
    SERVICE_SET_ROOM_TARGET,
    SERVICE_SET_SCHEDULE,
    CARDS,
    MANUFACTURER,
    group_device_id,
    room_device_id,
)
from .coordinator import MultisplitConfigEntry, MultisplitCoordinator
from .core.config import ConfigError, SystemConfig
from .core.schedule import DAYS, Mark, parse_time
from .core.naming import describe_missing
from .core.report import Report, notes as report_notes, withhold_thin
from .telemetry import read_into

_LOGGER = logging.getLogger(__name__)

#: How long after Home Assistant has started to wait before deciding a
#: configured entity is genuinely absent rather than merely late.
_STARTUP_GRACE = 60.0

SET_ROOM_TARGET_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ROOM): cv.string,
        vol.Required("temperature"): vol.All(vol.Coerce(float), vol.Range(min=0, max=40)),
        vol.Optional(ATTR_UNTIL): cv.datetime,
    }
)
ROOM_SCHEMA = vol.Schema({vol.Required(ATTR_ROOM): cv.string})
SET_AWAY_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ROOM): vol.All(cv.ensure_list, [cv.string]),
        vol.Required("away"): cv.boolean,
        vol.Optional(ATTR_UNTIL): cv.datetime,
    }
)


def _time(value):
    """'07:30', or minutes past midnight -- which is what an unquoted 07:30
    becomes in Home Assistant's YAML (1.1 reads it as base-60: 450)."""
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1440:
        return f"{value // 60:02d}:{value % 60:02d}"
    try:
        parse_time(value)
    except ValueError as error:
        raise vol.Invalid(str(error)) from error
    return value


#: A temperature that is a number at all. NaN passes every range check by
#: failing every comparison, so it is refused here, before it can be stored.
_TEMPERATURE = vol.All(vol.Coerce(float), vol.Range(min=0, max=40))


SET_SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ROOM): cv.string,
        vol.Required("days"): vol.All(cv.ensure_list, [vol.In(DAYS)], vol.Length(min=1)),
        vol.Required("marks"): vol.All(
            cv.ensure_list,
            [
                vol.Schema(
                    {
                        vol.Required("at"): _time,
                        vol.Required("temperature"): _TEMPERATURE,
                    }
                )
            ],
        ),
    }
)
EXPLAIN_SCHEMA = vol.Schema({vol.Optional(ATTR_ROOM): cv.string})
ROOM_REPORT_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ROOM): cv.string,
        vol.Exclusive("days", "start"): vol.All(vol.Coerce(float), vol.Range(min=0, min_included=False)),
        vol.Exclusive("since", "start"): cv.datetime,
        vol.Optional(ATTR_UNTIL): cv.datetime,
    }
)

#: Set up from the UI only; there is nothing to read from configuration.yaml.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services, once, for as long as Home Assistant runs.

    Here rather than in ``async_setup_entry`` so that they exist whether or
    not the entry is loaded: an automation that calls one while the entry is
    being reloaded, or has failed to set up, is then told why it did nothing
    instead of being told the service does not exist.
    """
    _async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MultisplitConfigEntry) -> bool:
    """Read the configuration, start the coordinator, publish the entities."""
    spec = await hass.async_add_executor_job(load_spec)
    answers = answers_of(entry)

    try:
        config: SystemConfig = await hass.async_add_executor_job(build, spec, answers)
    except MissingAnswers as error:
        # Not ConfigEntryNotReady: no amount of retrying answers a question.
        raise ConfigEntryError(
            f"the configuration is incomplete: {error}. Reconfigure the "
            "integration to fill it in."
        ) from error
    except ConfigError as error:
        # Log each problem as its own record before raising. A multi-line
        # exception message is the first thing a log viewer collapses, and the
        # list is the only useful part of it -- a count of four with the four
        # lines missing tells nobody anything.
        _LOGGER.error(
            "multisplit: the configuration is not valid — %d problem(s):",
            len(error.problems),
        )
        for problem in error.problems:
            _LOGGER.error("multisplit:   %s", problem)
        if error.missing:
            _LOGGER.error("multisplit: %s", ConfigError.STALE_HINT)

        # Not ConfigEntryNotReady: retrying will not fix a typo.
        raise ConfigEntryError(f"the configuration is not valid:\n{error}") from error

    # Keys this file predates, filled with their documented defaults. A
    # warning rather than an error: the file means what it always meant, but
    # it should say so.
    for notice in config.notices:
        _LOGGER.warning("multisplit: %s", notice)

    _async_register_devices(hass, entry, config)

    coordinator = MultisplitCoordinator(hass, entry, config)
    await coordinator.async_load_state()
    await coordinator.async_config_entry_first_refresh()
    coordinator.async_watch_sources()

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    await _async_register_card(hass)

    _async_check_entities_later(hass, entry, config)

    if not config.operation.apply_to_hardware:
        _LOGGER.warning(
            "multisplit: shadow mode — the plan is published but no unit will be "
            "commanded. Set operation.apply_to_hardware to true when the "
            "divergences from the existing automations have been reviewed."
        )

    return True


async def _async_register_card(hass: HomeAssistant) -> None:
    """Serve the cards and load them on every dashboard, once per run.

    Shipping the card inside the integration is what lets HACS install it:
    HACS treats a repository as one category, so a separate Lovelace card
    would need a repository of its own, and a resource entry by hand.
    """
    if hass.data.get(f"{DOMAIN}_card"):
        return
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    version = json.loads(
        await hass.async_add_executor_job(
            (Path(__file__).parent / "manifest.json").read_text, "utf-8"
        )
    )["version"]
    await hass.http.async_register_static_paths(
        [StaticPathConfig(url, str(Path(__file__).parent / file), True) for url, file in CARDS]
    )
    # The version busts the browser cache on upgrade; the files themselves
    # are served with long-lived cache headers.
    for url, _file in CARDS:
        add_extra_js_url(hass, f"{url}?v={version}")
    hass.data[f"{DOMAIN}_card"] = True


@callback
def _async_register_devices(
    hass: HomeAssistant, entry: ConfigEntry, config: SystemConfig
) -> None:
    """Create a device per outdoor unit, and one per room linked to it.

    Done here rather than from each entity's ``DeviceInfo`` because linking a
    device to its parent from an entity goes through ``via_device``, which
    Home Assistant has deprecated in favour of ``via_device_id``. The id only
    exists once the parent device has been created, which an entity cannot
    guarantee and setup can.
    """
    registry = dr.async_get(hass)

    for group in config.groups:
        outdoor = registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, group_device_id(entry.entry_id, group.key))},
            name=group.name,
            manufacturer=MANUFACTURER,
            model="Outdoor unit",
        )
        for room in config.rooms_in(group.key):
            registry.async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={(DOMAIN, room_device_id(entry.entry_id, room.key))},
                name=room.name,
                manufacturer=MANUFACTURER,
                model="Indoor unit",
                via_device_id=outdoor.id,
            )


@callback
def _async_check_entities_later(
    hass: HomeAssistant, entry: ConfigEntry, config: SystemConfig
) -> None:
    """Warn about configured entities that do not exist -- once it is fair to.

    Not at setup. Home Assistant does not order integration startup, so at the
    moment this one comes up the integration that provides the climate
    entities may not have registered any of them yet. Checking then reported
    every room as missing, which is alarming, wrong, and worse than silence:
    it teaches you to ignore the warning that will one day be right.

    So the check waits for Home Assistant to finish starting, and then for a
    grace period derived from the tick -- long enough for a slow integration,
    short enough that a genuine typo is reported while you are still looking.

    Nothing depends on this check. ``measurement.collect`` re-reads every
    entity on every cycle, so a room whose entity appears late starts working
    on its own; this only explains one that never does.
    """
    grace = max(_STARTUP_GRACE, 2 * config.operation.tick.total_seconds())

    async def _check(_now=None) -> None:
        for entity_id, why in measurement.uncommandable_entities(hass, config).items():
            _LOGGER.warning("multisplit: %s — %s", entity_id, why)

        missing = measurement.unavailable_entities(hass, config)
        if not missing:
            return
        # The suggestion is only worth offering once the state machine is
        # populated -- with an empty climate domain there is nothing to
        # compare against, which is exactly what happened when this ran too
        # early.
        described = describe_missing(missing, hass.states.async_entity_ids())
        _LOGGER.warning(
            "multisplit: %d configured %s not exist; a room missing its "
            "temperature has no reading, and one missing its window sensor is "
            "treated as closed: %s",
            len(missing),
            "entity does" if len(missing) == 1 else "entities do",
            "; ".join(described),
        )

    if hass.state is CoreState.running:
        entry.async_on_unload(async_call_later(hass, grace, _check))
        return

    started = False

    @callback
    def _after_start(_event) -> None:
        nonlocal started
        started = True
        entry.async_on_unload(async_call_later(hass, grace, _check))

    unsubscribe = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _after_start)

    @callback
    def _cancel_if_not_fired() -> None:
        # A once-listener removes itself when it fires, so unsubscribing after
        # that asks Home Assistant to remove a listener it no longer has --
        # which it logs as "Unable to remove unknown job listener" on every
        # reload.
        if not started:
            unsubscribe()

    entry.async_on_unload(_cancel_if_not_fired)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """A 0.7 entry kept nothing: the file in the configuration directory was
    the configuration. Import it once, so an upgrade answers no questions."""
    if entry.version >= 2:
        return True

    spec = await hass.async_add_executor_job(load_spec)
    answers, source = await hass.async_add_executor_job(
        import_from_disk, hass.config.config_dir, spec
    )
    if not answers:
        _LOGGER.error(
            "multisplit: upgrading needs the configuration this entry was "
            "running on, and neither %s nor %s is in the configuration "
            "directory. Reconfigure the integration, or put the file back "
            "and reload.",
            CONFIG_FILE,
            QUESTIONNAIRE_FILE,
        )
        return False

    hass.config_entries.async_update_entry(
        entry, options={**(entry.options or {}), ANSWERS: answers}, version=2
    )
    _LOGGER.info(
        "multisplit: imported the configuration from %s into the entry; that "
        "file is no longer read, and is no longer written either. "
        "multisplit.export_config renders it back out.",
        source,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MultisplitConfigEntry) -> bool:
    # A schedule saved in the last couple of seconds is still waiting in the
    # delayed save; a reload would otherwise read the file without it.
    await entry.runtime_data.store.async_flush()
    # The services stay registered: they belong to the integration, not to
    # the entry, and say so themselves when there is no entry to act on.
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _coordinators(hass: HomeAssistant) -> list[MultisplitCoordinator]:
    """The running controllers. Raises when there is none to act on."""
    entries: list[MultisplitConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(
            "Multi-split climate control is not running: it is either not set "
            "up, disabled, or failed to start. Check Settings > Devices & "
            "services."
        )
    return [entry.runtime_data for entry in entries]


def _resolve(hass: HomeAssistant, room: str) -> MultisplitCoordinator:
    for coordinator in _coordinators(hass):
        if any(spec.key == room for spec in coordinator.config.rooms):
            return coordinator
    known = sorted(
        spec.key for coordinator in _coordinators(hass) for spec in coordinator.config.rooms
    )
    raise HomeAssistantError(f"unknown room {room!r}; configured rooms are {known}")


@callback
def _async_register_services(hass: HomeAssistant) -> None:
    async def reload(call: ServiceCall) -> None:
        """Restart the controller without restarting Home Assistant."""
        for entry in hass.config_entries.async_entries(DOMAIN):
            await hass.config_entries.async_reload(entry.entry_id)

    async def export_config(call: ServiceCall) -> ServiceResponse:
        """The live configuration as commented YAML.

        The counterpart to seeding from a file: tune in the UI, export, and
        commit the result. Without this the repository a configuration came
        from quietly becomes a document that still looks authoritative.
        """
        entries = hass.config_entries.async_entries(DOMAIN)
        if not entries:
            raise HomeAssistantError("there is no configuration to export")
        spec = await hass.async_add_executor_job(load_spec)
        try:
            text = await hass.async_add_executor_job(
                render, spec, answers_of(entries[0])
            )
        except MissingAnswers as error:
            raise HomeAssistantError(
                f"the configuration is incomplete: {error}"
            ) from error
        return {"filename": CONFIG_FILE, "yaml": text}

    async def import_config(call: ServiceCall) -> None:
        """Re-seed the entry from the configuration directory.

        Replaces rather than merges: a half-applied configuration is harder
        to reason about than a wrong one, and the file it came from is the
        way back.
        """
        spec = await hass.async_add_executor_job(load_spec)
        answers, source = await hass.async_add_executor_job(
            import_from_disk, hass.config.config_dir, spec
        )
        if not source:
            raise HomeAssistantError(
                f"neither {CONFIG_FILE} nor {QUESTIONNAIRE_FILE} is in the "
                "configuration directory"
            )
        try:
            await hass.async_add_executor_job(build, spec, answers)
        except (MissingAnswers, ConfigError) as error:
            raise HomeAssistantError(
                f"{source} is not a valid configuration:\n{error}"
            ) from error
        for entry in hass.config_entries.async_entries(DOMAIN):
            hass.config_entries.async_update_entry(
                entry, options={**(entry.options or {}), ANSWERS: answers}
            )
        _LOGGER.info("multisplit: configuration re-imported from %s", source)

    async def explain(call: ServiceCall) -> ServiceResponse:
        room = call.data.get(ATTR_ROOM)
        if room:
            return _resolve(hass, room).explain(room)
        merged: dict = {"groups": {}, "rooms": {}, "pending_writes": [], "last_actions": []}
        for coordinator in _coordinators(hass):
            report = coordinator.explain()
            merged["at"] = report.get("at")
            merged["apply_to_hardware"] = report.get("apply_to_hardware")
            merged["away"] = report.get("away")
            merged["groups"].update(report.get("groups", {}))
            merged["rooms"].update(report.get("rooms", {}))
            merged["pending_writes"].extend(report.get("pending_writes", []))
            merged["last_actions"].extend(report.get("last_actions", []))
        return merged

    async def room_report(call: ServiceCall) -> ServiceResponse:
        """What the telemetry says about each room, over a range.

        The figures are those of tools/room_report.py, from the same code.
        The file is read in the background, a line at a time.
        """
        room = call.data.get(ATTR_ROOM)
        coordinators = [_resolve(hass, room)] if room else _coordinators(hass)

        def local(value):
            # A picker sends wall-clock time with no zone; read it as local.
            if value is not None and value.tzinfo is None:
                return value.replace(tzinfo=dt_util.get_default_time_zone())
            return value

        since = local(call.data.get("since"))
        until = local(call.data.get(ATTR_UNTIL))
        if "days" in call.data:
            since = dt_util.utcnow() - timedelta(days=call.data["days"])
        if since is not None and until is not None and until <= since:
            raise ServiceValidationError("'until' has to be later than the start of the range")

        merged: dict = {"rooms": [], "notes": [], "records": 0, "files": []}
        for coordinator in coordinators:
            config = coordinator.config
            # A room is in its band if the controller would not act on the
            # difference: the same deadband it decides with.
            tolerance = {
                spec.key: config.group(spec.group).policy.deadband for spec in config.rooms
            }
            report = Report(
                # A record holds until the next one, and the next one is at
                # most a heartbeat away -- two, allowing for one being late.
                # Beyond that the recorder was not running.
                max_gap=max(2 * config.telemetry.heartbeat, 2 * config.operation.tick),
                tolerance=tolerance,
                since=since,
                until=until,
                only_room=room,
            )
            files = coordinator.telemetry.files()
            unreadable = await hass.async_add_executor_job(read_into, report, files)

            min_hours = config.feedback.cooldown_min_hours
            names = {spec.key: spec.name for spec in config.rooms}
            summaries = report.summaries()
            merged["rooms"].extend(
                {**summary, "name": names.get(summary["room"], summary["room"])}
                for summary in withhold_thin(summaries, min_hours)
            )
            merged["resting_hours_needed"] = min_hours
            merged["notes"].extend(report_notes(summaries, min_hours))
            merged["records"] += report.records
            merged["files"].extend(path.name for path in files)
            merged["from"] = report.first.isoformat() if report.first else None
            merged["to"] = report.last.isoformat() if report.last else None
            if unreadable:
                merged["notes"].append(f"{unreadable} line(s) could not be read and were skipped.")
            if not config.telemetry.enabled:
                merged["notes"].append(
                    "Telemetry is switched off, so nothing new is being recorded. "
                    "Turn it on under Configure → Advanced → Telemetry."
                )
            if not files:
                merged["notes"].append("There is no telemetry file yet.")
            elif not report.records:
                merged["notes"].append("No records fall in that range.")
        return merged

    async def set_room_target(call: ServiceCall) -> None:
        room = call.data[ATTR_ROOM]
        until = call.data.get(ATTR_UNTIL)
        # The UI's datetime picker sends wall-clock time with no zone. Compared
        # with an aware "now" that raises on every cycle, so read it as local.
        if until is not None and until.tzinfo is None:
            until = until.replace(tzinfo=dt_util.get_default_time_zone())
        await _resolve(hass, room).async_set_override(
            room, call.data["temperature"], until
        )

    async def set_schedule(call: ServiceCall) -> None:
        room = call.data[ATTR_ROOM]
        marks = [
            Mark(parse_time(item["at"]), float(item["temperature"]))
            for item in call.data["marks"]
        ]
        if len({m.minute for m in marks}) != len(marks):
            raise HomeAssistantError("two marks at the same time")
        await _resolve(hass, room).async_set_schedule(
            room, list(call.data["days"]), marks, call.context
        )

    async def set_away(call: ServiceCall) -> None:
        """Rooms named: those rooms alone, optionally until a time. None: the house."""
        rooms = call.data.get(ATTR_ROOM) or []
        away = call.data["away"]
        until = call.data.get(ATTR_UNTIL)
        if until is not None and until.tzinfo is None:
            until = until.replace(tzinfo=dt_util.get_default_time_zone())
        if until is not None and not (rooms and away):
            raise HomeAssistantError(
                "'until' needs one or more rooms and away: true; the whole house "
                "stays away until the switch is turned off"
            )
        if not rooms:
            for coordinator in _coordinators(hass):
                await coordinator.async_set_away(away)
            return
        # Every name checked before anything changes, so a typo in the third
        # room does not leave the first two away.
        targets = [(_resolve(hass, room), room) for room in rooms]
        for coordinator, room in targets:
            await coordinator.async_set_room_away(room, away, until)

    async def clear_override(call: ServiceCall) -> None:
        room = call.data[ATTR_ROOM]
        await _resolve(hass, room).async_clear_override(room)

    async def resume_schedule(call: ServiceCall) -> None:
        room = call.data[ATTR_ROOM]
        await _resolve(hass, room).async_resume_schedule(room)

    # Reloading restarts the controller, so it is an admin's call.
    async_register_admin_service(hass, DOMAIN, SERVICE_RELOAD, reload)
    async_register_admin_service(hass, DOMAIN, SERVICE_IMPORT_CONFIG, import_config)
    hass.services.async_register(
        DOMAIN,
        SERVICE_EXPORT_CONFIG,
        export_config,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_EXPLAIN,
        explain,
        schema=EXPLAIN_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_ROOM_REPORT,
        room_report,
        schema=ROOM_REPORT_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_ROOM_TARGET, set_room_target, schema=SET_ROOM_TARGET_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CLEAR_OVERRIDE, clear_override, schema=ROOM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RESUME_SCHEDULE, resume_schedule, schema=ROOM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_SCHEDULE, set_schedule, schema=SET_SCHEDULE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_AWAY, set_away, schema=SET_AWAY_SCHEMA
    )
