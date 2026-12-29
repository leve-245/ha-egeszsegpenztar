"""Hibás portál, újraindítás, elutasított belépés."""
import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.egeszsegpenztar_hu.const import DOMAIN
from custom_components.egeszsegpenztar_hu.diagnostics import async_get_config_entry_diagnostics
from custom_components.egeszsegpenztar_hu.funds import LoginRejected, LoginUnclear, PortalError
from custom_components.egeszsegpenztar_hu.funds.gondoskodas import login_error

from test_gondoskodas import A, later, paths, portal, setup, st


def reauths(hass):
    return [f for f in hass.config_entries.flow.async_progress() if f["context"]["source"] == "reauth"]


async def restart(hass, entry):
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize(("status", "message", "kind"), [
    (401, None, LoginRejected),
    (500, "Hibás felhasználónév vagy jelszó", LoginRejected),
    (400, "Bad credentials", LoginRejected),
    (403, "A fiók zárolva", LoginRejected),
    (500, "Internal server error", LoginUnclear),
    (500, "Váratlan hiba, hibaazonosító: 12", LoginUnclear),
    (403, None, LoginUnclear),
    (500, None, PortalError),
    (503, "Karbantartás", PortalError),
])
def test_belepesi_hiba_oka(status, message, kind):
    assert type(login_error(status, {"message": message})) is kind


async def test_atmeneti_500_utan_folytatja(hass, hass_storage, aioclient_mock, freezer):
    portal(aioclient_mock); await setup(hass)
    portal(aioclient_mock, login=500, login_body={"message": "Internal server error"})
    await later(hass, freezer, hours=6, seconds=5)
    assert st(hass, "last_reading").attributes["ok"] is False and not reauths(hass)
    portal(aioclient_mock, free=49000); await later(hass, freezer, hours=6, seconds=5)
    assert float(st(hass, "balance").state) == 49000


async def test_ketes_belepes_haromszor(hass, hass_storage, aioclient_mock, freezer):
    portal(aioclient_mock); await setup(hass)
    portal(aioclient_mock, login=500, login_body={"message": "Internal server error"})
    for _ in range(6): await later(hass, freezer, hours=6, seconds=5)
    assert paths(aioclient_mock).count("/login") == 3 and len(reauths(hass)) == 1


@pytest.mark.parametrize("answer", [{"status": 503, "text": "<html>"}, {"status": 200, "text": "<html>"}, {"status": 200, "json": {}}])
async def test_ismeretlen_captcha_nem_kuld_jelszot(hass, hass_storage, aioclient_mock, answer):
    aioclient_mock.post(A + "/api/config/getcaptchaconfig", **answer)
    await setup(hass)
    assert paths(aioclient_mock) == ["/api/config/getcaptchaconfig"]


async def test_ujrainditas_leallas_alatt(hass, hass_storage, aioclient_mock, freezer):
    portal(aioclient_mock); e = await setup(hass)
    portal(aioclient_mock, free=46500); await later(hass, freezer, hours=6, seconds=5)
    portal(aioclient_mock, page=503); await restart(hass, e)
    assert e.state is ConfigEntryState.LOADED
    assert float(st(hass, "balance").state) == 46500 and float(st(hass, "self_help").state) == 1200
    assert float(st(hass, "last_change").state) == -3500 and st(hass, "last_reading").attributes["ok"] is False
    for _ in range(59): await later(hass, freezer, minutes=1)
    assert paths(aioclient_mock).count("/login") == 1
    portal(aioclient_mock, free=46000); await later(hass, freezer, minutes=2)
    assert float(st(hass, "balance").state) == 46000 and st(hass, "transaction").attributes["amount"] == 500


async def test_elso_indulas_leallas_alatt(hass, hass_storage, aioclient_mock, freezer):
    portal(aioclient_mock, page=503); e = await setup(hass)
    assert st(hass, "balance").state == "unavailable" and st(hass, "refresh").state != "unavailable"
    d = await async_get_config_entry_diagnostics(hass, e)
    assert d["allapot"] == "loaded" and d["utolso_sikeres"] is False
    portal(aioclient_mock); await later(hass, freezer, hours=1, seconds=5)
    assert float(st(hass, "balance").state) == 50000


async def test_diagnosztika_be_nem_toltve(hass, hass_storage, aioclient_mock):
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    e = MockConfigEntry(domain=DOMAIN, data={}); e.add_to_hass(hass)
    assert (await async_get_config_entry_diagnostics(hass, e))["valasz_szerkezete"] is None


async def test_elutasitas_ujrainditas_utan_is_megmarad(hass, hass_storage, aioclient_mock):
    portal(aioclient_mock); e = await setup(hass)
    portal(aioclient_mock, login=401); await restart(hass, e); await restart(hass, e); await restart(hass, e)
    assert paths(aioclient_mock).count("/login") == 1
    assert float(st(hass, "balance").state) == 50000
    # ugyanazzal a jelszóval is feloldható (például a zárolás megszűnt)
    portal(aioclient_mock, free=48000)
    r = await hass.config_entries.flow.async_configure(reauths(hass)[0]["flow_id"], {"password": e.data["password"]})
    await hass.async_block_till_done()
    assert r["reason"] == "reauth_successful" and not reauths(hass)
    assert float(st(hass, "balance").state) == 48000 and st(hass, "last_reading").attributes["ok"] is True


async def test_torles_a_mentett_adatot_is_torli(hass, hass_storage, aioclient_mock):
    portal(aioclient_mock); e = await setup(hass)
    assert f"{DOMAIN}.{e.entry_id}" in hass_storage
    await hass.config_entries.async_remove(e.entry_id); await hass.async_block_till_done()
    assert f"{DOMAIN}.{e.entry_id}" not in hass_storage
