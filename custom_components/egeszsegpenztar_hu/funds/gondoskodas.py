"""Gondoskodás Egészségpénztár, Tagi Portál. Csak olvas."""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import aiohttp
from yarl import URL

from homeassistant.util import dt as dt_util

from .common import Balance, CaptchaRequired, Item, LoginRejected, LoginUnclear, PortalError, structure

BASE_URL = "https://tagiportal.gondoskodasep.hu"
API = "/portalweb"
TIMEOUT = aiohttp.ClientTimeout(total=30)

# Csak az az üzenet jelent elutasítást, amelyik a belépési adatokról vagy a fiók zárolásáról szól.
_WRONG = re.compile(r"hibás|helytelen|érvénytelen|téves|rossz|nem megfelelő|nem egyezik|wrong|invalid|incorrect|\bbad\b", re.I)
_CREDENTIAL = re.compile(r"jelsz|felhasználó|\bazonosító|e-?mail|password|credential|user ?name", re.I)
_CREDIT = re.compile(r"jóvá|jova|befiz|credit", re.I)
_DEBIT = re.compile(r"levon|zárol|zarol|terhel|kifiz|költ|kolt", re.I)
_LOCKED = re.compile(r"zárol|letilt|\blocked\b|\bdisabled\b", re.I)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def login_error(status: int, body: Any) -> Exception:
    """A sikertelen belépés oka: elutasítás, kétes eset, vagy a portál hibája."""
    message = body.get("message") if isinstance(body, dict) else None
    if not isinstance(message, str):
        message = ""
    if status == 401:
        return LoginRejected(message)
    if status in (400, 403, 422, 500):
        if _LOCKED.search(message) or (_WRONG.search(message) and _CREDENTIAL.search(message)):
            return LoginRejected(message)
        if message or status != 500:
            return LoginUnclear(f"belépés: HTTP {status} {message}".strip())
    return PortalError(f"belépés: HTTP {status}")


def _money(value: Any) -> float | None:
    """Összeg számként vagy szövegként ("12 345 Ft")."""
    if isinstance(value, str) and (m := re.fullmatch(r"([-−]?)([\d\s.]+)(?:,\d+)?(?:Ft|HUF)?", value.strip())):
        digits = re.sub(r"\D", "", m[2])
        return float(digits) * (-1 if m[1] else 1) if digits else None
    return _number(value)


def parse_item(raw: Any) -> Item | None:
    """Egy számlaforgalmi tétel. Az irányt a fajtája adja, mert az összeg előjele nem biztos."""
    if not isinstance(raw, dict) or raw.get("id") is None:
        return None
    date = re.match(r"(\d{4})\D(\d{2})\D(\d{2})", str(raw.get("datum") or ""))
    amount = _money(raw.get("osszeg"))
    if not date or amount is None:
        return None
    kind = str(raw.get("tipus") or "")
    if _CREDIT.search(kind) and amount >= 0:
        signed: float | None = amount
    elif amount < 0 or _DEBIT.search(kind):
        signed = -abs(amount)
    else:
        signed = None
    name = " ".join(str(raw.get("megnevezes") or "").split())
    return Item(str(raw["id"]), "-".join(date.groups()), signed, raw.get("konyvelt") is False, name or None)


def item_kind(raw: Any) -> str:
    """Hibakereséshez: a tétel fajtája és előjele, név, dátum és összeg nélkül."""
    if not isinstance(raw, dict):
        return type(raw).__name__
    amount = _money(raw.get("osszeg"))
    kind = re.sub(r"\d", "9", str(raw.get("tipus")))[:30]
    return f"{kind} {'?' if amount is None else '-' if amount < 0 else '+'} könyvelt={raw.get('konyvelt')}"


def parse_balance(page: Any) -> Balance:
    """Kiveszi az összegeket az egyenleg oldal válaszából."""
    summary = page.get("egyenlegOsszesites") if isinstance(page, dict) else None
    free = _number(summary.get("szabadonFelhasznalhatoOsszeg")) if isinstance(summary, dict) else None
    if free is None:
        raise PortalError("A válaszban nincs egyenleg")
    rows = page.get("szamlaforgalom")
    years = page.get("osszesitettEvek")
    this_year = str(dt_util.now().year)
    year = next(
        (y for y in (years if isinstance(years, list) else []) if isinstance(y, dict) and str(y.get("ev")) == this_year), {}
    )
    spent = _money(year.get("osszesTerheles"))
    items = [i for i in map(parse_item, rows if isinstance(rows, list) else []) if i]
    return Balance(
        free=free,
        self_help=_number(summary.get("onsegelyezoEgyenlegOsszeg")),
        unused_tax_credit=_number(summary.get("kihasznalatlanAdokedvezmenyOsszeg")),
        used_tax_credit=_number(summary.get("kihasznaltAdokedvezmenyOsszeg")),
        payable_for_tax_credit=_number(summary.get("maxBefizetendoOsszeg")),
        spent_this_year=None if spent is None else abs(spent),
        topped_up_this_year=_money(year.get("osszesJovairas")),
        items=sorted(items, key=lambda i: i.date, reverse=True),
    )


class PortalClient:
    """Minden lekérdezés friss munkamenetet használ, és a végén kilép."""

    def __init__(self, session: aiohttp.ClientSession, username: str, password: str, base: str = BASE_URL) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._base = base
        self.last_structure: Any = None
        self.last_kinds: list[str] = []

    async def _post(self, path: str, body: Any = None) -> tuple[int, Any]:
        headers = {"Accept": "application/json", "Origin": self._base, "Referer": f"{self._base}/login"}
        token = self._session.cookie_jar.filter_cookies(URL(self._base + API + path)).get("XSRF-TOKEN")
        if token:
            headers["X-XSRF-TOKEN"] = token.value
        kwargs: dict[str, Any] = {} if body is None else {"json": body}
        try:
            async with self._session.post(
                self._base + API + path, headers=headers, timeout=TIMEOUT, allow_redirects=False, **kwargs
            ) as resp:
                text = await resp.text()
                status = resp.status
        except (aiohttp.ClientError, asyncio.TimeoutError, UnicodeDecodeError) as err:
            # a kivétel típusa elég: a szövege kérésadatot tartalmazhatna
            raise PortalError(type(err).__name__) from None
        try:
            return status, json.loads(text) if text else None
        except ValueError:
            return status, None

    async def fetch(self) -> Balance:
        """Belép, lekéri az egyenleget, kilép."""
        self._session.cookie_jar.clear()
        status, captcha = await self._post("/api/config/getcaptchaconfig")
        if status != 405:  # 405: a portálon nincs ilyen beállítás
            enabled = captcha.get("enabled") if status == 200 and isinstance(captcha, dict) else None
            if enabled is None:  # ha nem derül ki, a jelszót nem küldjük el
                raise PortalError(f"robotellenőrzés beállítása: HTTP {status}")
            if enabled:
                raise CaptchaRequired
        status, body = await self._post(
            "/login", {"username": self._username, "password": self._password, "isAdminLogin": False}
        )
        if status != 200:
            raise login_error(status, body)
        if isinstance(body, dict) and body.get("passwordChangeRequired"):
            raise LoginRejected("A portál jelszócserét kér")
        try:
            status, page = await self._post("/api/egyenlegem/getegyenlegemoldal")
            if status in (400, 411, 415):
                status, page = await self._post("/api/egyenlegem/getegyenlegemoldal", {})
            if status != 200:
                raise PortalError(f"egyenleg: HTTP {status}")
            self.last_structure = structure(page)
            rows = page.get("szamlaforgalom") if isinstance(page, dict) else None
            self.last_kinds = [item_kind(r) for r in rows] if isinstance(rows, list) else []
            return parse_balance(page)
        finally:
            try:
                await self._post("/logout")
            except PortalError:
                pass
            self._session.cookie_jar.clear()
