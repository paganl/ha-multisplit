"""Away: one switch for the whole house.

While it is on, every room aims for the away setback instead of its
schedule -- except a room someone has just turned up by hand, because a
person home early should not be left in a cold room. Switching it either way
clears manual overrides, so a tweak from this morning does not hold one room
warm all the time the house is empty.

Flip it from the dashboard, or from a presence automation. Its state is kept
across restarts.
"""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import MultisplitConfigEntry, MultisplitCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: MultisplitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([AwaySwitch(coordinator)])


class AwaySwitch(CoordinatorEntity[MultisplitCoordinator], SwitchEntity):
    """The house is empty: every room to its setback."""

    # Deliberately on no device: it belongs to the house, not to an outdoor
    # unit or a room, and an entity with no device keeps its name exactly as
    # written -- so neither the name nor the entity id moves.
    _attr_has_entity_name = True
    _attr_icon = "mdi:home-export-outline"
    _attr_name = "Multi-split away"

    def __init__(self, coordinator: MultisplitCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}:away"

    @property
    def is_on(self) -> bool:
        return self.coordinator.away

    @property
    def extra_state_attributes(self) -> dict:
        # `multisplit_away` lets the schedule card find this switch without
        # mistaking another integration's for it.
        return {
            "away_target": self.coordinator.config.intent.away_target,
            "multisplit_away": True,
        }

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_away(True)
        # The plan refresh is debounced; the switch itself should not wait.
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_away(False)
        self.async_write_ha_state()
