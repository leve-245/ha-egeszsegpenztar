"""A kártya kiszolgálása és felvétele az erőforrások közé."""
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.egeszsegpenztar_hu.card import URL
from custom_components.egeszsegpenztar_hu.const import DOMAIN
from test_gondoskodas import CRED, portal


async def _setup(hass, urls=()):
    assert await async_setup_component(hass, "lovelace", {})
    res = hass.data["lovelace"].resources
    await res.async_get_info()
    for u in urls:
        await res.async_create_item({"res_type": "module", "url": u})
    e = MockConfigEntry(domain=DOMAIN, data=CRED, unique_id="x"); e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done()
    return e, lambda: [i["url"] for i in res.async_items()]


async def test_felveszi_kiszolgalja_es_torli(hass, aioclient_mock, hass_client):
    portal(aioclient_mock); e, urls = await _setup(hass, ["/local/mas-card.js"])
    assert urls() == ["/local/mas-card.js", f"{URL}?v=0.0.2-beta"]
    r = await (await hass_client()).get(URL)
    assert r.status == 200 and "egeszsegpenztar-card" in await r.text()
    await hass.config_entries.async_reload(e.entry_id); await hass.async_block_till_done()
    assert len(urls()) == 2
    await hass.config_entries.async_remove(e.entry_id); await hass.async_block_till_done()
    assert urls() == ["/local/mas-card.js"]


async def test_kezi_masolat_es_regi_verzio_atall(hass, aioclient_mock):
    portal(aioclient_mock)
    _, urls = await _setup(hass, ["/local/egeszsegpenztar-card.js?v=1", f"{URL}?v=0.0.1"])
    assert urls() == [f"{URL}?v=0.0.2-beta"]
