"""Hitelesítő kód: RFC 6238 mintaértékek, kulcs beolvasása, és a beállítás egy kitalált pénztárral."""
import base64
import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.egeszsegpenztar_hu.const import DOMAIN
from custom_components.egeszsegpenztar_hu.funds import FUNDS, Balance, Fund, LoginRejected, totp
from custom_components.egeszsegpenztar_hu.funds.totp import clean_secret, code
from test_gondoskodas import later, st

RFC = base64.b32encode(b"12345678901234567890").decode()

@pytest.mark.parametrize(("t", "k"), [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"), (2000000000, "279037"), (20000000000, "353130")])
def test_rfc(t, k): assert code(RFC, t) == k

@pytest.mark.parametrize("raw", [RFC.lower(), " ".join(RFC[i:i + 4] for i in range(0, 32, 4)), f"otpauth://totp/X:y?secret={RFC}&issuer=X"])
def test_kulcs(raw): assert clean_secret(raw) == RFC

@pytest.mark.parametrize("raw", ["123456", "", "nem kulcs!", "otpauth://totp/x"])
def test_rossz_kulcs(raw): assert clean_secret(raw) is None


class Kliens:
    """Kitalált portál: egy kódot csak egyszer fogad el."""
    last_structure, last_kinds, hasznalt, osszeg = None, [], [], 1000
    def __init__(self, session, username, password, get_code): self.p, self.k = password, get_code
    async def fetch(self):
        kod = await self.k()
        if self.p != "jó" or kod in Kliens.hasznalt or kod == "000000": raise LoginRejected("nem jó")
        Kliens.hasznalt.append(kod); return Balance(Kliens.osszeg)


@pytest.fixture
def proba(hass, hass_storage, monkeypatch):
    monkeypatch.setitem(FUNDS, "proba", Fund("Próba", "https://proba.invalid", Kliens, totp=True))
    monkeypatch.setattr("custom_components.egeszsegpenztar_hu.config_flow.FUND", str)  # a legördülő csak a valódiakat ismeri
    Kliens.hasznalt, Kliens.osszeg = [], 1000


async def beallit(hass, mod, *valaszok):
    f = hass.config_entries.flow
    r = await f.async_init(DOMAIN, context={"source": SOURCE_USER})
    r = await f.async_configure(r["flow_id"], {"fund": "proba", "username": "x", "password": "jó"}); assert r["menu_options"] == ["totp", "code"]
    r = await f.async_configure(r["flow_id"], {"next_step_id": mod})
    for be, hiba in valaszok:
        r = await f.async_configure(r["flow_id"], be); assert r.get("errors") == hiba, r
    await hass.async_block_till_done(); return r["result"]


async def test_automata(hass, proba, freezer):
    freezer.move_to("2026-12-29 10:00:00+01:00")
    e = await beallit(hass, "totp", ({"totp_secret": "123456"}, {"totp_secret": "invalid_totp"}), ({"totp_secret": RFC.lower()}, None))
    assert e.data["totp_secret"] == RFC and float(st(hass, "balance").state) == 1000
    assert len(Kliens.hasznalt) == 1 and st(hass, "code") is None and st(hass, "refresh")   # indításkor nem küldi el újra a kódot
    Kliens.osszeg = 900; await later(hass, freezer, hours=6, seconds=5)
    assert float(st(hass, "balance").state) == 900 and len(Kliens.hasznalt) == 2


async def test_automata_megvarja_az_uj_kodot(monkeypatch):
    ora = [90.0]; vart = []
    async def alvas(s): vart.append(s); ora[0] += s
    monkeypatch.setattr(totp.time, "time", lambda: ora[0]); monkeypatch.setattr(totp.asyncio, "sleep", alvas)
    k = totp.AutoCode(RFC); assert await k() == code(RFC, 90) and await k() == code(RFC, 121) and vart == [31]


async def test_kezi(hass, proba, freezer):
    freezer.move_to("2026-12-29 10:00:00+01:00")
    e = await beallit(hass, "code", ({"code": "12"}, {"code": "invalid_code"}), ({"code": "111 111"}, None))
    assert "totp_secret" not in e.data and float(st(hass, "balance").state) == 1000 and st(hass, "refresh") is None
    Kliens.osszeg = 700; await later(hass, freezer, hours=30); assert Kliens.hasznalt == ["111111"]   # magától nem lép be
    async def be(kod): await hass.services.async_call("text", "set_value", {"entity_id": st(hass, "code").entity_id, "value": kod}, blocking=True); await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError, match="nem jó"): await be("000000")
    assert not hass.config_entries.flow.async_progress()                                              # elgépelés után nem tilt le
    await be("222222"); assert float(st(hass, "balance").state) == 700 and st(hass, "transaction").attributes["amount"] == 300
    assert st(hass, "code").state == "unknown"                                                        # a kód nem marad meg
    await hass.config_entries.async_reload(e.entry_id); await hass.async_block_till_done()
    assert float(st(hass, "balance").state) == 700 and Kliens.hasznalt == ["111111", "222222"]


async def test_modvaltas(hass, proba, freezer):
    freezer.move_to("2026-12-29 10:00:00+01:00"); f = hass.config_entries.flow
    e = await beallit(hass, "totp", ({"totp_secret": RFC}, None))
    r = await f.async_init(DOMAIN, context={"source": "reconfigure", "entry_id": e.entry_id})
    r = await f.async_configure(r["flow_id"], {"password": "jó"}); r = await f.async_configure(r["flow_id"], {"next_step_id": "code"})
    r = await f.async_configure(r["flow_id"], {"code": "333333"}); await hass.async_block_till_done()
    assert r["reason"] == "reconfigure_successful" and "totp_secret" not in e.data and st(hass, "code") and st(hass, "refresh") is None


async def test_kulcs_nelkuli_penztarnal_nincs_mezo(hass, hass_storage, aioclient_mock):
    from test_gondoskodas import CRED, portal
    portal(aioclient_mock); e = MockConfigEntry(domain=DOMAIN, data=CRED); e.add_to_hass(hass)
    r = await e.start_reauth_flow(hass)
    assert [str(k) for k in r["data_schema"].schema] == ["password"]
