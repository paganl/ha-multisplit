"""The dashboard cards the integration serves.

There is no JavaScript test run in this repository, so these check the part
that has gone wrong before and that Python can see: every card the
integration promises to serve is a file that exists, defines the element it
is named for, and offers itself to the card picker under that name.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from custom_components.multisplit.const import CARD_FILE, CARD_URL, CARDS  # noqa: E402

PACKAGE = Path(__file__).resolve().parent.parent / "custom_components" / "multisplit"


def test_the_schedule_card_is_still_served_where_it_was():
    assert (CARD_URL, CARD_FILE) in CARDS


@pytest.mark.parametrize(("url", "file"), CARDS)
def test_each_card_is_a_file_that_defines_its_element(url, file):
    path = PACKAGE / file
    assert path.is_file(), f"{file} is listed to be served and does not exist"
    assert url.rsplit("/", 1)[1] == path.name, "served under its own file name"

    source = path.read_text(encoding="utf-8")
    element = path.stem
    assert f'customElements.define("{element}"' in source
    # Loaded twice on one page -- a tab left open across an upgrade is pushed
    # the new versioned URL -- it must not define its element a second time.
    assert f'if (!customElements.get("{element}"))' in source
    assert f'card.type === "{element}"' in source, "nor list itself twice in the picker"
    assert re.search(rf'type:\s*"{re.escape(element)}"', source), (
        "the card picker entry must name the same element"
    )
    # A custom card that pulls anything from the network breaks on an
    # installation with no internet, which is most of the point of this one.
    assert not re.search(r"https?://", source), "a card must not load anything remote"


def test_the_room_feedback_card_asks_the_service_and_nothing_else():
    source = (PACKAGE / "frontend" / "multisplit-room-feedback-card.js").read_text(encoding="utf-8")
    assert 'service: "room_report"' in source
    assert "return_response: true" in source
    # Read-only: it must not be able to change anything.
    assert "callService(" not in source


async def test_every_card_is_served_and_loaded_once(hass):
    """Both cards are registered as static files and added to the frontend,
    with the version on the URL so an upgrade is not served from cache."""
    import json
    from unittest.mock import AsyncMock, MagicMock, patch

    from custom_components.multisplit import _async_register_card

    version = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))["version"]
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()

    with patch("homeassistant.components.frontend.add_extra_js_url") as add_url:
        await _async_register_card(hass)
        await _async_register_card(hass)  # a reload must not register twice

    hass.http.async_register_static_paths.assert_awaited_once()
    (served,) = hass.http.async_register_static_paths.await_args.args
    assert [(item.url_path, Path(item.path).name) for item in served] == [
        (url, Path(file).name) for url, file in CARDS
    ]
    assert all(Path(item.path).is_file() for item in served)
    assert [call.args[1] for call in add_url.call_args_list] == [
        f"{url}?v={version}" for url, _ in CARDS
    ]
