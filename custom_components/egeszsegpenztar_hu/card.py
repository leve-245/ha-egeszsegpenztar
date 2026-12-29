"""A kártya az integrációval együtt érkezik: felvesszük az irányítópult erőforrásai közé."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
FILE = "egeszsegpenztar-card.js"
URL = f"/{DOMAIN}/{FILE}"


async def async_serve_card(hass: HomeAssistant) -> None:
    """Kiszolgálja a kártya fájlját."""
    path = Path(__file__).parent / "frontend" / FILE
    await hass.http.async_register_static_paths([StaticPathConfig(URL, str(path), True)])


async def _resources(hass: HomeAssistant) -> Any | None:
    """A felületen szerkeszthető erőforráslista; YAML-ben vezetett listánál None."""
    resources = getattr(hass.data.get("lovelace"), "resources", None)
    if not hasattr(resources, "async_create_item"):
        return None
    await resources.async_get_info()  # ez tölti be a listát; előtte nem szabad írni
    return resources


def _is_card(item: dict[str, Any]) -> bool:
    """A mi címünk, vagy a kártya korábban kézzel a www mappába másolt példánya."""
    path = item.get("url", "").split("?")[0]
    return path == URL or (path.startswith("/local/") and path.endswith(f"/{FILE}"))


async def async_add_card(hass: HomeAssistant, version: str) -> None:
    """Felveszi a kártyát, vagy frissíti a címében a verziót."""
    url = f"{URL}?v={version}"
    try:
        if (resources := await _resources(hass)) is not None:
            found = [item for item in resources.async_items() if _is_card(item)]
            if not found:
                await resources.async_create_item({"res_type": "module", "url": url})
            elif found[0]["url"] != url:
                await resources.async_update_item(found[0]["id"], {"res_type": "module", "url": url})
            for item in found[1:]:
                await resources.async_delete_item(item["id"])
            return
    except Exception:  # noqa: BLE001 - az egyenleg a kártya nélkül is működjön
        _LOGGER.warning("A kártyát nem sikerült felvenni az erőforrások közé", exc_info=True)
    add_extra_js_url(hass, url)


async def async_remove_card(hass: HomeAssistant) -> None:
    """Az utolsó tagság törlésekor a kártya is kikerül a listából."""
    try:
        if (resources := await _resources(hass)) is not None:
            for item in [i for i in resources.async_items() if i.get("url", "").split("?")[0] == URL]:
                await resources.async_delete_item(item["id"])
    except Exception:  # noqa: BLE001
        _LOGGER.warning("A kártyát nem sikerült kivenni az erőforrások közül", exc_info=True)
