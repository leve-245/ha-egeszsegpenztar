"""Napi négy lekérdezés; az egyenleg változásából költés vagy jóváírás lesz."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_FUND, DOMAIN, INTERVAL, MAX_UNCLEAR, RETRY_INTERVAL, STORE_VERSION
from .funds import FUNDS, Balance, CaptchaRequired, LoginRejected, LoginUnclear, PortalError

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class Change:
    """Egy észlelt egyenlegváltozás."""

    amount: float
    balance: float
    time: datetime


@dataclass(slots=True)
class PortalData:
    """Amit az entitások mutatnak."""

    balance: Balance
    read_at: datetime
    month: str
    spent: float = 0
    topped_up: float = 0
    change: Change | None = None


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
        self.client = self.fund.client(
            async_create_clientsession(hass), entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD]
        )
        self._store = entry_store(hass, entry)
        self._saved: dict = {}
        self.new_change: Change | None = None

    async def async_restore(self) -> None:
        """Induláskor az utolsó mentett egyenleg látszik, amíg a portál nem válaszol."""
        self._saved = await self._store.async_load() or {}
        read_at = dt_util.parse_datetime(self._saved.get("read_at") or "")
        if read_at is None:
            return
        month = dt_util.now().strftime("%Y-%m")
        balance = Balance(self._saved["free"], self._saved.get("self_help"), self._saved.get("unused_tax_credit"))
        self.data = PortalData(balance, read_at, month, *self._month_totals(month), self._last_change(read_at))

    def _month_totals(self, month: str) -> tuple[float, float]:
        if self._saved.get("month") != month:
            return 0, 0
        return self._saved.get("spent", 0), self._saved.get("topped_up", 0)

    def _last_change(self, default: datetime) -> Change | None:
        if not (last := self._saved.get("change")):
            return None
        return Change(last["amount"], last["balance"], dt_util.parse_datetime(last["time"]) or default)

    async def _reject(self, message: str) -> ConfigEntryAuthFailed:
        """Megjegyzi az elutasítást, hogy újraindítás után se küldjük el újra a rossz jelszót."""
        self._saved = {**self._saved, "rejected": True}
        await self._store.async_save(self._saved)
        return ConfigEntryAuthFailed(message or "Hibás azonosító vagy jelszó")

    async def _async_update_data(self) -> PortalData:
        self.new_change = None
        if self._saved.get("rejected"):  # hibás jelszóval nem próbálkozunk újra, hogy a fiók ne tiltódjon le
            raise ConfigEntryAuthFailed("A portál visszautasította a belépést")
        try:
            balance = await self.client.fetch()
        except LoginRejected as err:
            raise await self._reject(str(err)) from None
        except LoginUnclear as err:  # lehet rossz jelszó is: ritkán és csak néhányszor próbáljuk
            unclear = self._saved.get("unclear", 0) + 1
            self._saved = {**self._saved, "unclear": unclear}
            if unclear >= MAX_UNCLEAR:
                raise await self._reject(str(err)) from None
            await self._store.async_save(self._saved)
            self.update_interval = INTERVAL
            raise UpdateFailed(str(err)) from None
        except CaptchaRequired:
            self.update_interval = INTERVAL
            raise UpdateFailed("A portál robotellenőrzést kér, így nem kérdezhető le") from None
        except PortalError as err:
            self.update_interval = RETRY_INTERVAL
            raise UpdateFailed(str(err)) from None
        self.update_interval = INTERVAL

        now = dt_util.now()
        month = now.strftime("%Y-%m")
        data = PortalData(balance, now, month, *self._month_totals(month), self._last_change(now))
        previous = self._saved.get("free")
        if previous is not None and abs(diff := balance.free - previous) >= 1:
            self.new_change = data.change = Change(diff, balance.free, now)
            data = replace(data, spent=data.spent + max(0, -diff), topped_up=data.topped_up + max(0, diff))
        self._saved = {
            "free": balance.free,
            "self_help": balance.self_help,
            "unused_tax_credit": balance.unused_tax_credit,
            "read_at": now.isoformat(),
            "month": month,
            "spent": data.spent,
            "topped_up": data.topped_up,
            "change": data.change
            and {"amount": data.change.amount, "balance": data.change.balance, "time": data.change.time.isoformat()},
        }
        await self._store.async_save(self._saved)
        return data
