"""Egy utánzott portállal: siker, költés, hibás jelszó, leállás, CAPTCHA."""
import json
from datetime import timedelta
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from custom_components.egeszsegpenztar_hu.const import DOMAIN
from custom_components.egeszsegpenztar_hu.funds.gondoskodas import BASE_URL
from custom_components.egeszsegpenztar_hu.diagnostics import async_get_config_entry_diagnostics

A = BASE_URL + "/portalweb"
CRED = {"fund": "gondoskodas", "username": "teszt@example.com", "password": "Titok-123456"}

def portal(m, free=50000, login=200, login_body=None, page=200, captcha=False):
    m.clear_requests()
    m.post(A + "/api/config/getcaptchaconfig", json={"enabled": captcha, "publicKey": None})
    m.post(A + "/login", status=login, json=login_body or {"reducedMode": False, "passwordChangeRequired": False})
    m.post(A + "/api/egyenlegem/getegyenlegemoldal", status=page, json={"egyenlegOsszesites": {"szabadonFelhasznalhatoOsszeg": free, "onsegelyezoEgyenlegOsszeg": 1200, "kihasznalatlanAdokedvezmenyOsszeg": 90000}, "szamlaforgalom": [{"megnevezes": "Kék Patika 12", "osszeg": -3500}], "osszesitettEvek": []})
    m.post(A + "/logout", status=200)

def paths(m): return [str(c[1]).replace(A, "") for c in m.mock_calls]
def st(hass, key):
    from homeassistant.helpers import entity_registry as er
    for e in er.async_get(hass).entities.values():
        if e.platform == DOMAIN and e.translation_key == key: return hass.states.get(e.entity_id)

async def setup(hass):
    e = MockConfigEntry(domain=DOMAIN, data=CRED, unique_id=CRED["username"]); e.add_to_hass(hass)
    await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done(); return e

async def later(hass, freezer, **kw):
    freezer.tick(timedelta(**kw)); async_fire_time_changed(hass, dt_util.utcnow()); await hass.async_block_till_done(wait_background_tasks=True)

async def test_flow(hass, aioclient_mock):
    portal(aioclient_mock, login=401, login_body={"message": "Hibás jelszó"})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], dict(CRED))
    assert r["errors"] == {"base": "invalid_auth"} and r["description_placeholders"]["detail"] == "Hibás jelszó"
    portal(aioclient_mock)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], dict(CRED))
    assert r["type"] == "create_entry"
    assert aioclient_mock.mock_calls[1][2] == {"username": CRED["username"], "password": CRED["password"], "isAdminLogin": False}
    assert paths(aioclient_mock)[:4] == ["/api/config/getcaptchaconfig", "/login", "/api/egyenlegem/getegyenlegemoldal", "/logout"]

async def test_captcha_nem_kuld_jelszot(hass, aioclient_mock):
    portal(aioclient_mock, captcha=True)
    e = await setup(hass)
    assert e.state is ConfigEntryState.LOADED and st(hass, "balance").state == "unavailable"
    assert "/login" not in paths(aioclient_mock)

async def test_koltes_es_feltoltes(hass, aioclient_mock, freezer):
    freezer.move_to("2027-01-10 08:00:00+01:00")
    portal(aioclient_mock); e = await setup(hass)
    assert e.state is ConfigEntryState.LOADED
    assert float(st(hass, "balance").state) == 50000 and float(st(hass, "unused_tax_credit").state) == 90000
    assert st(hass, "transaction").state == "unknown"      # első olvasás nem költés
    portal(aioclient_mock, free=46500); await later(hass, freezer, hours=6, seconds=5)
    ev = st(hass, "transaction")
    assert ev.attributes["event_type"] == "spending" and ev.attributes["amount"] == 3500 and ev.attributes["balance"] == 46500
    assert float(st(hass, "spent_this_month").state) == 3500 and float(st(hass, "last_change").state) == -3500
    was = ev.state; await later(hass, freezer, hours=6, seconds=5)
    assert st(hass, "transaction").state == was                 # változatlan egyenleg nem szól újra
    portal(aioclient_mock, free=66500); await later(hass, freezer, hours=6, seconds=5)
    assert st(hass, "transaction").attributes["event_type"] == "top_up" and float(st(hass, "topped_up_this_month").state) == 20000
    # újraindítás közbeni költés is kiderül
    await hass.config_entries.async_unload(e.entry_id); portal(aioclient_mock, free=60000)
    await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done()
    assert st(hass, "transaction").attributes["amount"] == 6500 and float(st(hass, "spent_this_month").state) == 10000
    freezer.move_to("2027-02-01 08:00:00+01:00"); await later(hass, freezer, hours=7)
    assert float(st(hass, "spent_this_month").state) == 0

async def test_leallas_megtartja_es_orankent_ujra(hass, aioclient_mock, freezer):
    portal(aioclient_mock); await setup(hass)
    portal(aioclient_mock, page=503); await later(hass, freezer, hours=6, seconds=5)
    assert float(st(hass, "balance").state) == 50000 and st(hass, "last_reading").attributes["ok"] is False
    assert paths(aioclient_mock)[-1] == "/logout"
    portal(aioclient_mock, free=49000); await later(hass, freezer, hours=1, seconds=5)
    assert float(st(hass, "balance").state) == 49000

async def test_hibas_jelszo_csak_egyszer(hass, aioclient_mock, freezer):
    portal(aioclient_mock); await setup(hass)
    portal(aioclient_mock, login=401); await later(hass, freezer, hours=6, seconds=5)
    assert paths(aioclient_mock).count("/login") == 1
    for _ in range(3): await later(hass, freezer, hours=6, seconds=5)
    assert paths(aioclient_mock).count("/login") == 1           # nem tiltatjuk le a fiókot
    assert [f["context"]["source"] for f in hass.config_entries.flow.async_progress()] == ["reauth"]

async def test_diagnosztika_es_naplo_titok_nelkul(hass, aioclient_mock, caplog):
    portal(aioclient_mock); e = await setup(hass)
    t = json.dumps(await async_get_config_entry_diagnostics(hass, e), ensure_ascii=False)
    for titok in ("50000", "3500", "Patika", "Titok", "teszt@"): assert titok not in t
    assert "szabadonFelhasznalhatoOsszeg" in t and "Titok-123456" not in caplog.text
