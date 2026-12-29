"""Közös típusok: minden pénztár modulja ezeket használja."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Protocol


class PortalError(Exception):
    """A portál nem érhető el, vagy ismeretlen választ adott."""


class LoginRejected(Exception):
    """A portál visszautasította a belépést."""


class LoginUnclear(PortalError):
    """A belépés nem sikerült, de nem derül ki, hogy a jelszó vagy a portál hibája-e."""


class CaptchaRequired(Exception):
    """A portál robotellenőrzést kér; ezt nem kerüljük meg."""


@dataclass(slots=True)
class Balance:
    """Összegek forintban; None, ha a pénztár nem adja meg."""

    free: float
    self_help: float | None = None
    unused_tax_credit: float | None = None


def structure(value: Any, depth: int = 0) -> Any:
    """A válasz szerkezete, értékek nélkül (hibakereséshez)."""
    if depth > 6:
        return "…"
    if isinstance(value, dict):
        return {k: structure(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return {"darab": len(value), "elso": structure(value[0], depth + 1) if value else None}
    if isinstance(value, str):
        return "szöveg: " + re.sub(r"[^\W\d_]", "a", re.sub(r"\d", "9", value))[:40]
    if value is None or isinstance(value, bool):
        return value
    return "szám"


class FundClient(Protocol):
    """Amit egy pénztár moduljának tudnia kell."""

    last_structure: Any

    async def fetch(self) -> Balance:
        """Belép, lekéri az egyenleget, kilép."""
