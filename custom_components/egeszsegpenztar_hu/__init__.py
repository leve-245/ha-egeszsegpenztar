"""Magyar egészségpénztári egyenlegek (nem hivatalos, csak olvas)."""
from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import GondiCoordinator, GondiEntry, entry_store

PLATFORMS = [Platform.BUTTON, Platform.EVENT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: GondiEntry) -> bool:
    """Beállítás."""
    coordinator = GondiCoordinator(hass, entry)
    await coordinator.async_restore()
    # Nem async_config_entry_first_refresh: annak hibája után a HA percenként újra belépne.
    # Így a beállítás betöltődik, és a koordinátor a saját ütemében próbálkozik.
    await coordinator.async_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GondiEntry) -> bool:
    """Leállítás."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: GondiEntry) -> None:
    """Törléskor a mentett egyenleg is törlődik."""
    await entry_store(hass, entry).async_remove()
