"""Kézi mód: a hitelesítő alkalmazás kódjának beírása indítja a lekérdezést."""
from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GondiEntry
from .entity import GondiEntity, remove_entity


async def async_setup_entry(hass: HomeAssistant, entry: GondiEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """A mező csak kézi módban van."""
    if entry.runtime_data.manual:
        add([GondiCode(entry.runtime_data, "code")])
    else:
        remove_entity(hass, entry, "text", "code")


class GondiCode(GondiEntity, TextEntity):
    """Kódmező; a beírt kód nem marad meg."""

    _attr_icon = "mdi:shield-key-outline"
    _attr_native_min = 6
    _attr_native_max = 6
    _attr_pattern = r"\d{6}"
    _attr_native_value = None

    @property
    def available(self) -> bool:
        return True  # adat nélkül is be lehessen írni

    async def async_set_value(self, value: str) -> None:
        """Belépés a kóddal."""
        await self.coordinator.async_refresh_with_code(value)
