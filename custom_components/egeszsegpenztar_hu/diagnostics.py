"""Hibakereső adat: csak a válasz szerkezete, összegek és személyes adatok nélkül."""
from homeassistant.core import HomeAssistant

from .coordinator import GondiEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: GondiEntry) -> dict:
    """Diagnosztika."""
    c = getattr(entry, "runtime_data", None)  # be nem töltött beállításnál nincs
    return {
        "allapot": entry.state.value,
        "utolso_sikeres": c.last_update_success if c else None,
        "tetelek_fajtai": c.client.last_kinds if c else None,
        "valasz_szerkezete": c.client.last_structure if c else None,
    }
