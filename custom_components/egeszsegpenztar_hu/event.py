"""Esemény minden új egyenlegváltozáskor."""
from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GondiEntry
from .entity import GondiEntity


async def async_setup_entry(hass: HomeAssistant, entry: GondiEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Esemény felvétele."""
    add([GondiEvent(entry.runtime_data, "transaction")])


class GondiEvent(GondiEntity, EventEntity):
    """Költés vagy jóváírás."""

    _attr_event_types = ["spending", "top_up"]
    _attr_icon = "mdi:bell-ring-outline"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._fire()  # az induláskor észlelt változás se vesszen el
        self.async_write_ha_state()

    def _fire(self) -> None:
        if change := self.coordinator.new_change:
            self.coordinator.new_change = None
            self._trigger_event(
                "spending" if change.amount < 0 else "top_up",
                {"amount": abs(change.amount), "balance": change.balance},
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        self._fire()
        super()._handle_coordinator_update()
