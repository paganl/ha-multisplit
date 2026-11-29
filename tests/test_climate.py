"""The climate entity's temperature surface.

Home Assistant 2026.11 renamed the climate temperature members with a
`native_` prefix and deprecated the old ones; they go in 2027.11. The
integration still admits older versions, so both forms have to be possible
-- and they must never both be present, because *defining* a deprecated
member is what logs the warning, whether or not anything reads it.

This asserts the right set for whatever Home Assistant is installed, so the
day CI moves to a newer core the wrong combination fails here rather than in
somebody's log.
"""

from __future__ import annotations

import pytest

pytest.importorskip("homeassistant")

from homeassistant.const import UnitOfTemperature  # noqa: E402

from custom_components.multisplit.climate import (  # noqa: E402
    NATIVE_TEMPERATURE,
    RoomClimate,
)

#: Renamed in 2026.11. The entity implements the first two; the other three
#: it does not provide at all, in either form.
RENAMED = (
    "current_temperature",
    "target_temperature",
    "target_temperature_high",
    "target_temperature_low",
)

#: Explicitly *not* renamed, and still in the native unit. Named here so a
#: future reader does not helpfully "finish the job".
UNCHANGED = ("min_temp", "max_temp", "target_temperature_step")


def test_the_values_are_provided_under_the_native_names() -> None:
    own = vars(RoomClimate)
    assert "native_current_temperature" in own
    assert "native_target_temperature" in own


def test_the_two_forms_are_never_both_present() -> None:
    own = vars(RoomClimate)
    deprecated = [name for name in RENAMED if name in own]
    if NATIVE_TEMPERATURE:
        assert deprecated == [], (
            "Home Assistant has the native members, so the deprecated ones "
            f"must not be defined; found {deprecated}"
        )
    else:
        assert deprecated == ["current_temperature", "target_temperature"], (
            "Home Assistant predates the native members, so the old names "
            "have to be provided or core reads nothing"
        )


def test_the_unit_is_declared_once_under_the_right_name() -> None:
    own = vars(RoomClimate)
    if NATIVE_TEMPERATURE:
        assert own.get("_attr_native_temperature_unit") is UnitOfTemperature.CELSIUS
        assert "_attr_temperature_unit" not in own
    else:
        assert own.get("_attr_temperature_unit") is UnitOfTemperature.CELSIUS


def test_the_members_that_were_not_renamed_are_left_alone() -> None:
    """min_temp, max_temp and the step were always in the native unit and
    did not gain a native_ form. Named here so a future reader does not
    helpfully finish the job and invent members core will never read."""
    for name in UNCHANGED:
        assert not hasattr(RoomClimate, f"native_{name}"), name


def test_the_old_names_still_return_the_same_values() -> None:
    """Where the aliases exist they must be the very same functions, not a
    second implementation that can drift."""
    if NATIVE_TEMPERATURE:
        pytest.skip("the deprecated members are not defined on this version")
    assert RoomClimate.current_temperature is RoomClimate.native_current_temperature
    assert RoomClimate.target_temperature is RoomClimate.native_target_temperature
