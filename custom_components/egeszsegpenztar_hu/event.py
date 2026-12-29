"""Esemény minden új tételkor."""
from datetime import datetime
from functools import partial

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .coordinator import Change, GondiEntry
from .entity import GondiEntity


async def async_setup_entry(hass: HomeAssistant, entry: GondiEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Esemény felvétele."""
    add([GondiEvent(entry.runtime_data, "transaction")])


class GondiEvent(GondiEntity, EventEntity):
    """Költés vagy jóváírás."""

    _attr_event_types = ["spending", "top_up"]
    _attr_icon = "mdi:bell-ring-outline"

    _unrecorded_attributes = frozenset({"name"})  # az adatbázisba ne kerüljön

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._fire_all()  # az induláskor észlelt változás se vesszen el
        self.async_write_ha_state()

    def _fire_all(self) -> None:
        """Másodpercenként egyet jelez, hogy az automatizmusok mindegyiket külön lássák."""
        changes, self.coordinator.new_changes = self.coordinator.new_changes, []
        for delay, change in enumerate(changes):
            if delay == 0:
                self._fire(change)
            else:
                self.async_on_remove(async_call_later(self.hass, delay, partial(self._fire_later, change)))

    def _fire(self, change: Change) -> None:
        attrs = {"amount": abs(change.amount), "balance": change.balance, "date": change.date}
        if change.name:
            attrs["name"] = change.name
        self._trigger_event("spending" if change.amount < 0 else "top_up", attrs)

    @callback
    def _fire_later(self, change: Change, _now: datetime) -> None:
        self._fire(change)
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._fire_all()
        super()._handle_coordinator_update()
