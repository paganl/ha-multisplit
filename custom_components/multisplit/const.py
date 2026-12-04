"""Names shared across the integration. No tunable values live here."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "multisplit"

CONFIG_FILE = "multisplit.yaml"
QUESTIONNAIRE_FILE = "questionnaire.yaml"

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.SENSOR,
    Platform.SWITCH,
]

SERVICE_RELOAD = "reload"
SERVICE_EXPLAIN = "explain"
SERVICE_SET_ROOM_TARGET = "set_room_target"
SERVICE_CLEAR_OVERRIDE = "clear_override"
SERVICE_RESUME_SCHEDULE = "resume_schedule"
SERVICE_SET_SCHEDULE = "set_schedule"
SERVICE_SET_AWAY = "set_away"
SERVICE_EXPORT_CONFIG = "export_config"
SERVICE_IMPORT_CONFIG = "import_config"
SERVICE_ROOM_REPORT = "room_report"

#: Where the schedule card is served from. The integration serves it itself,
#: so it needs no separate install and no dashboard resource.
CARD_URL = "/multisplit_static/multisplit-schedule-card.js"
CARD_FILE = "frontend/multisplit-schedule-card.js"

#: Every card the integration serves, as (url, file). The schedule card's
#: names above are kept for anything that already refers to them.
CARDS = (
    (CARD_URL, CARD_FILE),
    (
        "/multisplit_static/multisplit-room-feedback-card.js",
        "frontend/multisplit-room-feedback-card.js",
    ),
)

ATTR_ROOM = "room"
ATTR_UNTIL = "until"

MANUFACTURER = "Multi-split climate control"


def group_device_id(entry_id: str, group: str) -> str:
    return f"{entry_id}:{group}"


def room_device_id(entry_id: str, room: str) -> str:
    return f"{entry_id}:room:{room}"
