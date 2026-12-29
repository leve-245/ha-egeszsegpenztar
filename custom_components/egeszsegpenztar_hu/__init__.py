"""Magyar egészségpénztári egyenlegek (nem hivatalos, csak olvas)."""
from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .card import async_add_card, async_remove_card, async_serve_card
from .const import DOMAIN
from .coordinator import GondiCoordinator, GondiEntry, entry_store

PLATFORMS = [Platform.BUTTON, Platform.EVENT, Platform.SENSOR, Platform.TEXT]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """A kártya kiszolgálása."""
    await async_serve_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GondiEntry) -> bool:
    """Beállítás."""
    await async_add_card(hass, str((await async_get_integration(hass, DOMAIN)).version))
    coordinator = GondiCoordinator(hass, entry)
    # Nem async_config_entry_first_refresh: annak hibája után a HA percenként újra belépne.
    # Így a beállítás betöltődik, és a koordinátor a saját ütemében próbálkozik.
    await coordinator.async_start()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GondiEntry) -> bool:
    """Leállítás."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: GondiEntry) -> None:
    """Törléskor a mentett egyenleg is törlődik."""
    await entry_store(hass, entry).async_remove()
    if not hass.config_entries.async_entries(DOMAIN):
        await async_remove_card(hass)
