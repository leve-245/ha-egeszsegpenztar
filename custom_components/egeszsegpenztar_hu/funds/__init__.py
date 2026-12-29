"""A támogatott pénztárak. Új pénztár: egy modul, és egy sor a FUNDS-ban."""
from collections.abc import Callable
from dataclasses import dataclass

import aiohttp

from . import gondoskodas
from .common import Balance, CaptchaRequired, FundClient, LoginRejected, LoginUnclear, PortalError

__all__ = [
    "FUNDS", "Balance", "CaptchaRequired", "Fund", "FundClient", "LoginRejected", "LoginUnclear", "PortalError",
]


@dataclass(frozen=True, slots=True)
class Fund:
    """Egy pénztár."""

    name: str
    url: str
    client: Callable[[aiohttp.ClientSession, str, str], FundClient]


FUNDS: dict[str, Fund] = {
    "gondoskodas": Fund("Gondoskodás Egészségpénztár", gondoskodas.BASE_URL, gondoskodas.PortalClient),
}
