"""A támogatott pénztárak. Új pénztár: egy modul, és egy sor a FUNDS-ban."""
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

import aiohttp

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

from ..const import CONF_TOTP

from . import gondoskodas
from .common import Balance, CaptchaRequired, FundClient, Item, LoginRejected, LoginUnclear, PortalError
from .totp import AutoCode

__all__ = [
    "FUNDS", "Balance", "CaptchaRequired", "Fund", "FundClient", "Item", "LoginRejected", "LoginUnclear", "PortalError",
]


@dataclass(frozen=True, slots=True)
class Fund:
    """Egy pénztár."""

    name: str
    url: str
    client: Callable[..., FundClient]
    totp: bool = False  # hitelesítő alkalmazás kódja is kell; ekkor a client negyedik paramétere a kódot adó függvény

    def connect(
        self, session: aiohttp.ClientSession, data: Mapping[str, Any], code: Callable[[], Awaitable[str]] | None = None
    ) -> FundClient:
        """Kliens a belépési adatokkal; a kódot a mentett kulcs vagy a megadott függvény adja."""
        login = (data[CONF_USERNAME], data[CONF_PASSWORD])
        if not self.totp:
            return self.client(session, *login)
        return self.client(session, *login, AutoCode(data[CONF_TOTP]) if CONF_TOTP in data else code)


FUNDS: dict[str, Fund] = {
    "gondoskodas": Fund("Gondoskodás Egészségpénztár", gondoskodas.BASE_URL, gondoskodas.PortalClient),
}
