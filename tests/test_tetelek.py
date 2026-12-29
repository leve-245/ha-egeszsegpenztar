"""Számlatörténet: korábbi egyenlegek, havi összeg, tételenkénti esemény, nevek kapcsolója."""
import json
import pytest
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.egeszsegpenztar_hu.const import DOMAIN
from custom_components.egeszsegpenztar_hu.diagnostics import async_get_config_entry_diagnostics
from custom_components.egeszsegpenztar_hu.funds import Item
from custom_components.egeszsegpenztar_hu.funds.gondoskodas import _money, parse_item
from custom_components.egeszsegpenztar_hu.ledger import balances, merge, month_totals
from test_gondoskodas import A, CRED, later, portal, st


def nyers(id, datum, osszeg, tipus="levonás", konyvelt=True, nev="Kék Patika"):
    return {"id": id, "tipus": tipus, "megnevezes": f"Kártyás fizetés:{nev}   ", "egyeb": "Kártya: 1", "datum": datum, "osszeg": osszeg, "konyvelt": konyvelt}

REGI = [nyers(3, "2026.12.22", 4000), nyers(2, "2026.12.02", 1000), nyers(1, "2026.11.24", 9000, "jóváírás", nev="Befizetés")]

def oldal(m, free, tetelek):
    portal(m, free=free); m.clear_requests(); portal_json = {
        "egyenlegOsszesites": {"szabadonFelhasznalhatoOsszeg": free, "onsegelyezoEgyenlegOsszeg": 0, "kihasznaltAdokedvezmenyOsszeg": 150000, "kihasznalatlanAdokedvezmenyOsszeg": 0, "maxBefizetendoOsszeg": 0},
        "szamlaforgalom": tetelek, "osszesitettEvek": [{"ev": "2026", "osszesJovairas": "300000", "osszesTerheles": "-12500"}, {"ev": "2025", "osszesJovairas": "1", "osszesTerheles": "2"}]}
    m.post(A + "/api/config/getcaptchaconfig", json={"enabled": False}); m.post(A + "/login", json={}); m.post(A + "/logout", status=200)
    m.post(A + "/api/egyenlegem/getegyenlegemoldal", json=portal_json)

async def indit(hass, **options):
    e = MockConfigEntry(domain=DOMAIN, data=CRED, unique_id="x", options=options); e.add_to_hass(hass)
    await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done(); return e

def szam(hass, k): return float(st(hass, k).state)


@pytest.mark.parametrize(("raw", "amount"), [
    (nyers(1, "2026.12.01", 500, "Zárolt", False), -500), (nyers(1, "2026.12.01", -500, "ismeretlen"), -500),
    (nyers(1, "2026.12.01", 500, "JOVAIRAS"), 500), (nyers(1, "2026.12.01.", "1 500 Ft", "Terhelés"), -1500), (nyers(1, "2026.12.01", 500, "furcsa"), None)])
def test_irany(raw, amount): assert parse_item(raw).amount == amount

@pytest.mark.parametrize("raw", [None, {}, {"id": 1}, nyers(1, "tegnap", 5), nyers(1, "2026.12.01", None)])
def test_hibas_tetel_kimarad(raw): assert parse_item(raw) is None

def test_osszeg(): assert [_money(x) for x in ("12 345 Ft", "-10", "1\u00a0000", "abc", "", None, 7)] == [12345, -10, 1000, None, None, None, 7]

def test_konyveles_nem_duplaz_es_hianynal_ujrakezdi():
    z = Item("a", "2026-12-10", -500, True); k = Item("b", "2026-12-11", -500); r = Item("r", "2026-12-01", 100)
    assert [i.id for i in merge([z, r], [k, r])] == ["b", "r"]
    uj = [Item(f"n{n}", "2026-12-20", -1) for n in range(5)]
    assert merge([k, r], uj) == uj and merge([k], []) == [k]
    assert [x.balance for x in balances([k, Item("?", "2026-12-05", None), r], 1000)] == [1000, 1500, None]
    assert month_totals([k, r], "2026-12") == (500, 100, False) and month_totals([k, r, Item("n", "2026-11-30", 1)], "2026-12")[2]


async def test_elozmeny_havi_es_eves(hass, hass_storage, aioclient_mock, freezer):
    freezer.move_to("2026-12-29 10:00:00+01:00"); oldal(aioclient_mock, 50000, REGI); e = await indit(hass)
    assert szam(hass, "spent_this_month") == 5000              # a telepítés előtti decemberi tételek is
    assert (szam(hass, "spent_this_year"), szam(hass, "topped_up_this_year"), szam(hass, "used_tax_credit")) == (12500, 300000, 150000)
    t = st(hass, "last_item").attributes["items"]
    assert [(i["date"], i["amount"], i["balance"]) for i in t] == [("2026-12-22", -4000, 50000), ("2026-12-02", -1000, 54000), ("2026-11-24", 9000, 55000)]
    # név alapból sehol
    d = json.dumps(await async_get_config_entry_diagnostics(hass, e), ensure_ascii=False)
    assert "Patika" not in str(hass.states.async_all()) + json.dumps(hass_storage[f"{DOMAIN}.{e.entry_id}"], ensure_ascii=False) + d
    assert "levonás + könyvelt=True" in d and "2026" not in d and "4000" not in d


async def test_minden_tetel_kulon_esemeny(hass, hass_storage, aioclient_mock, freezer):
    freezer.move_to("2026-12-29 10:00:00+01:00"); oldal(aioclient_mock, 50000, REGI); await indit(hass, show_names=True)
    assert st(hass, "last_item").attributes["items"][0]["name"] == "Kártyás fizetés:Kék Patika"
    kapott = []
    async_track_state_change_event(hass, st(hass, "transaction").entity_id, callback(lambda ev: kapott.append(ev.data["new_state"])))
    ket = [nyers(5, "2026.12.29", 20000, "jóváírás", nev="Befizetés"), nyers(4, "2026.12.28", 3000, "zárolt", False, "Zöld Patika")]
    oldal(aioclient_mock, 67000, ket + REGI); await later(hass, freezer, hours=6, seconds=5); await later(hass, freezer, seconds=2)
    assert [(s.attributes["event_type"], s.attributes["amount"], s.attributes["balance"]) for s in kapott] == [("spending", 3000, 47000), ("top_up", 20000, 67000)]
    assert kapott[0].attributes["name"].endswith("Zöld Patika") and kapott[0].state != kapott[1].state
    # a zárolás könyvelése új azonosítóval: nincs esemény, nincs dupla költés
    oldal(aioclient_mock, 67000, [nyers(6, "2026.12.29", 3000, nev="Zöld Patika"), ket[0]] + REGI); await later(hass, freezer, hours=6, seconds=5)
    assert len(kapott) == 2 and szam(hass, "spent_this_month") == 8000


async def test_ha_nem_stimmel_egyben_jelzi(hass, hass_storage, aioclient_mock, freezer):
    freezer.move_to("2026-12-29 10:00:00+01:00"); oldal(aioclient_mock, 50000, REGI); await indit(hass)
    oldal(aioclient_mock, 45000, [nyers(4, "2026.12.29", 3000)] + REGI); await later(hass, freezer, hours=6, seconds=5)
    assert st(hass, "transaction").attributes["amount"] == 5000


async def test_kikapcsolva_a_mentett_nev_is_eltunik(hass, hass_storage, aioclient_mock, freezer):
    freezer.move_to("2026-12-29 10:00:00+01:00"); oldal(aioclient_mock, 50000, REGI); e = await indit(hass, show_names=True)
    r = await hass.config_entries.options.async_init(e.entry_id)
    await hass.config_entries.options.async_configure(r["flow_id"], {"show_names": False}); await hass.async_block_till_done()
    assert "Patika" not in json.dumps(hass_storage[f"{DOMAIN}.{e.entry_id}"], ensure_ascii=False) + str(hass.states.async_all())


async def test_regi_mentesrol_frissit(hass, hass_storage, aioclient_mock, freezer):
    freezer.move_to("2026-12-29 10:00:00+01:00"); oldal(aioclient_mock, 49000, REGI)
    e = MockConfigEntry(domain=DOMAIN, data=CRED, unique_id="x"); e.add_to_hass(hass); k = f"{DOMAIN}.{e.entry_id}"
    hass_storage[k] = {"version": 1, "minor_version": 1, "key": k, "data": {"free": 50000, "self_help": 0, "unused_tax_credit": 0, "read_at": "2026-12-29T05:00:00+01:00", "month": "2026-12", "spent": 0, "topped_up": 0, "change": {"amount": -5, "balance": 50000, "time": "2026-12-29T05:00:00+01:00"}}}
    await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done()
    assert st(hass, "transaction").attributes["amount"] == 1000 and szam(hass, "spent_this_month") == 5000
