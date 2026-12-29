"""Számlatörténet a lekérdezésekben látott tételekből.

A portál egyszerre csak az utolsó néhány tételt adja, ezért a korábbiakat megőrizzük.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from .funds import Item

LIMIT = 100
WINDOW = 5  # ennyi tételt ad a portál; ha mind új, közben kimaradhatott valami


@dataclass(slots=True)
class Row:
    """Egy tétel és az utána maradt egyenleg."""

    item: Item
    balance: float | None


def merge(old: list[Item], new: list[Item]) -> list[Item]:
    """A friss tételek elöl, mögöttük a régebbiek; a legújabb az első."""
    if not new:
        return old
    ids = {i.id for i in new}
    if len(new) >= WINDOW and not ids & {i.id for i in old}:
        return new[:LIMIT]  # kimaradhatott tétel, a régiekből már nem számolható egyenleg
    oldest = min(i.date for i in new)
    # az eltűnt zárolást a könyvelt párja váltotta le, különben kétszer számítana
    kept = [i for i in old if i.id not in ids and not (i.pending and i.date >= oldest)]
    return sorted([*new, *kept], key=lambda i: i.date, reverse=True)[:LIMIT]


def balances(items: list[Item], free: float) -> list[Row]:
    """Visszafelé számolja ki az egyes tételek utáni egyenleget."""
    rows: list[Row] = []
    after: float | None = free
    for item in items:
        rows.append(Row(item, after))
        after = None if after is None or item.amount is None else after - item.amount
    return rows


def month_totals(items: list[Item], month: str) -> tuple[float, float, bool]:
    """A hónap költése, jóváírása, és hogy biztosan minden tétel megvan-e."""
    rows = [i for i in items if i.date.startswith(month)]
    complete = any(i.date < month for i in items) and all(i.amount is not None for i in rows)
    amounts = [i.amount or 0 for i in rows]
    return -sum(a for a in amounts if a < 0), sum(a for a in amounts if a > 0), complete


def without_names(items: list[Item]) -> list[Item]:
    """A tételek neve egészségügyi adat: kikapcsolva se nem látszik, se nem mentjük."""
    return [replace(i, name=None) for i in items]
