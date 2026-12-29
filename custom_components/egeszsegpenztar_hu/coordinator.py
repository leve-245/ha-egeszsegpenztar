"""Napi négy lekérdezés; a számlatételekből és az egyenleg változásából költés vagy jóváírás lesz."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_FUND, CONF_SHOW_NAMES, CONF_TOTP, DOMAIN, INTERVAL, MAX_UNCLEAR, RETRY_INTERVAL, SEEDS, STORE_VERSION
from .funds import FUNDS, Balance, CaptchaRequired, Item, LoginRejected, LoginUnclear, PortalError
from .ledger import Row, balances, merge, month_totals, without_names

_LOGGER = logging.getLogger(__name__)
EXTRA = (
    "self_help", "unused_tax_credit", "used_tax_credit", "payable_for_tax_credit", "spent_this_year", "topped_up_this_year",
)


@dataclass(slots=True)
class Change:
    """Egy észlelt egyenlegváltozás."""

    amount: float
    balance: float
    time: datetime
    date: str | None = None
    name: str | None = None


@dataclass(slots=True)
class PortalData:
    """Amit az entitások mutatnak."""

    balance: Balance
    read_at: datetime
    month: str
    spent: float = 0
    topped_up: float = 0
    change: Change | None = None
    rows: list[Row] = field(default_factory=list)


type GondiEntry = ConfigEntry[GondiCoordinator]


def entry_store(hass: HomeAssistant, entry: ConfigEntry) -> Store[dict]:
    """A tagság mentett adatai."""
    return Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}", private=True)


async def async_clear_rejection(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Sikeres újbóli belépés után a lekérdezés újra indulhat."""
    store = entry_store(hass, entry)
    if saved := await store.async_load():
        await store.async_save({k: v for k, v in saved.items() if k not in ("rejected", "unclear")})


class GondiCoordinator(DataUpdateCoordinator[PortalData]):
    """A portál lekérdezése."""

    config_entry: GondiEntry

    def __init__(self, hass: HomeAssistant, entry: GondiEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, update_interval=INTERVAL)
        self.fund = FUNDS[entry.data[CONF_FUND]]
        self.manual = self.fund.totp and CONF_TOTP not in entry.data  # a kódot mindig kézzel írják be
        self._code: str | None = None
        self._seed: Balance | None = hass.data.get(SEEDS, {}).pop(entry.unique_id, None)
        if self.manual:
            self.update_interval = None
        self.client = self.fund.connect(async_create_clientsession(hass), entry.data, self._typed_code)
        self._store = entry_store(hass, entry)
        self._saved: dict = {}
        self.new_changes: list[Change] = []
        self._show_names = entry.options.get(CONF_SHOW_NAMES, False)

    async def _typed_code(self) -> str:
        """A beírt kód, egyetlen belépésre."""
        code, self._code = self._code, None
        if code is None:
            raise LoginUnclear("Hiányzik a hitelesítő kód")
        return code

    async def async_start(self) -> None:
        """Első lekérdezés; kézi módban kód nélkül a mentett egyenleg marad."""
        await self.async_restore()
        if self._seed is not None or not self.manual:
            await self.async_refresh()

    async def async_refresh_with_code(self, code: str) -> None:
        """Kézi mód: lekérdezés a most beírt kóddal."""
        self._code = code
        try:
            await self.async_refresh()
        finally:
            self._code = None
        if not self.last_update_success:
            raise HomeAssistantError(f"Nem sikerült a lekérdezés: {self.last_exception}")

    def _pace(self, interval: timedelta) -> None:
        self.update_interval = None if self.manual else interval

    async def _fetch(self) -> Balance:
        """Kézi módban nincs magától ismétlés, ezért ott a hiba nem tiltja le a további próbát."""
        if self._seed is not None:
            seed, self._seed = self._seed, None
            return seed
        try:
            return await self.client.fetch()
        except (LoginRejected, LoginUnclear) as err:
            if self.manual:
                raise UpdateFailed(str(err) or "a portál visszautasította a belépést") from None
            raise

    async def async_restore(self) -> None:
        """Induláskor az utolsó mentett egyenleg látszik, amíg a portál nem válaszol."""
        self._saved = await self._store.async_load() or {}
        read_at = dt_util.parse_datetime(self._saved.get("read_at") or "")
        if read_at is None:
            return
        month = dt_util.now().strftime("%Y-%m")
        balance = Balance(self._saved["free"], **{k: self._saved.get(k) for k in EXTRA})
        items = self._items()
        self.data = PortalData(
            balance, read_at, month, *self._totals(items, month), self._last_change(read_at), balances(items, balance.free)
        )

    def _items(self) -> list[Item]:
        items = [Item(**i) for i in self._saved.get("items", [])]
        return items if self._show_names else without_names(items)

    def _month_totals(self, month: str) -> tuple[float, float]:
        if self._saved.get("month") != month:
            return 0, 0
        return self._saved.get("spent", 0), self._saved.get("topped_up", 0)

    def _totals(self, items: list[Item], month: str) -> tuple[float, float]:
        """A tételekből számol; ha a hónap eleje hiányzik, az egyenleg változásaiból látott összeg az alsó határ."""
        seen = self._month_totals(month)
        spent, topped_up, complete = month_totals(items, month)
        return (spent, topped_up) if complete else (max(spent, seen[0]), max(topped_up, seen[1]))

    def _find_changes(self, free: float, known: list[Item], items: list[Item], now: datetime) -> list[Change]:
        """Az új tételek külön, ha pontosan kiadják a változást; különben az egész különbség egyben."""
        previous = self._saved.get("free")
        if previous is None or abs(diff := free - previous) < 1:
            return []
        ids = {i.id for i in known}
        fresh = [i for i in items if i.id not in ids] if ids else []
        if fresh and all(i.amount for i in fresh) and abs(sum(i.amount or 0 for i in fresh) - diff) < 1:
            changes = []
            for item in reversed(fresh):  # a legrégebbivel kezdve
                previous += item.amount or 0
                changes.append(Change(item.amount or 0, previous, now, item.date, item.name))
            return changes
        return [Change(diff, free, now)]

    def _last_change(self, default: datetime) -> Change | None:
        if not (last := self._saved.get("change")):
            return None
        return Change(last["amount"], last["balance"], dt_util.parse_datetime(last["time"]) or default, last.get("date"),
                      last.get("name") if self._show_names else None)

    async def _reject(self, message: str) -> ConfigEntryAuthFailed:
        """Megjegyzi az elutasítást, hogy újraindítás után se küldjük el újra a rossz jelszót."""
        self._saved = {**self._saved, "rejected": True}
        await self._store.async_save(self._saved)
        return ConfigEntryAuthFailed(message or "Hibás azonosító vagy jelszó")

    async def _async_update_data(self) -> PortalData:
        self.new_changes = []
        if self._saved.get("rejected"):  # hibás jelszóval nem próbálkozunk újra, hogy a fiók ne tiltódjon le
            raise ConfigEntryAuthFailed("A portál visszautasította a belépést")
        try:
            balance = await self._fetch()
        except LoginRejected as err:
            raise await self._reject(str(err)) from None
        except LoginUnclear as err:  # lehet rossz jelszó is: ritkán és csak néhányszor próbáljuk
            unclear = self._saved.get("unclear", 0) + 1
            self._saved = {**self._saved, "unclear": unclear}
            if unclear >= MAX_UNCLEAR:
                raise await self._reject(str(err)) from None
            await self._store.async_save(self._saved)
            self._pace(INTERVAL)
            raise UpdateFailed(str(err)) from None
        except CaptchaRequired:
            self._pace(INTERVAL)
            raise UpdateFailed("A portál robotellenőrzést kér, így nem kérdezhető le") from None
        except PortalError as err:
            self._pace(RETRY_INTERVAL)
            raise UpdateFailed(str(err)) from None
        self._pace(INTERVAL)

        now = dt_util.now()
        month = now.strftime("%Y-%m")
        known = self._items()
        items = merge(known, balance.items if self._show_names else without_names(balance.items))
        self.new_changes = self._find_changes(balance.free, known, items, now)
        seen = self._month_totals(month)
        amounts = [c.amount for c in self.new_changes]
        change = self.new_changes[-1] if self.new_changes else self._last_change(now)
        self._saved = {
            "free": balance.free,
            **{k: getattr(balance, k) for k in EXTRA},
            "read_at": now.isoformat(),
            "month": month,
            "spent": seen[0] - sum(a for a in amounts if a < 0),
            "topped_up": seen[1] + sum(a for a in amounts if a > 0),
            "change": change and {**asdict(change), "time": change.time.isoformat()},
            "items": [asdict(i) for i in items],
        }
        await self._store.async_save(self._saved)
        return PortalData(balance, now, month, *self._totals(items, month), change, balances(items, balance.free))
