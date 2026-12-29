"""Kézi frissítés."""
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GondiEntry
from .entity import GondiEntity


async def async_setup_entry(hass: HomeAssistant, entry: GondiEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Gomb felvétele."""
    add([GondiRefresh(entry.runtime_data, "refresh")])


class GondiRefresh(GondiEntity, ButtonEntity):
    """Frissítés most."""

    _attr_icon = "mdi:refresh"

    @property
    def available(self) -> bool:
        return True  # adat nélkül is lehessen újrapróbálni

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
