"""Közös alap."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GondiCoordinator


def remove_entity(hass: HomeAssistant, entry: ConfigEntry, platform: str, key: str) -> None:
    """A másik belépési módhoz tartozó entitás eltávolítása."""
    registry = er.async_get(hass)
    if entity_id := registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}"):
        registry.async_remove(entity_id)


class GondiEntity(CoordinatorEntity[GondiCoordinator]):
    """Hiba esetén az utolsó ismert érték marad."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GondiCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=coordinator.fund.name,
            manufacturer=coordinator.fund.name,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.fund.url,
        )

    @property
    def available(self) -> bool:
        return self.coordinator.data is not None
