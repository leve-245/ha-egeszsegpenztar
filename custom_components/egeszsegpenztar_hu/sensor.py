"""Szenzorok."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GondiEntry, PortalData
from .entity import GondiEntity
from .ledger import Row


@dataclass(frozen=True, kw_only=True)
class Desc(SensorEntityDescription):
    """Leírás értékkel."""

    value: Callable[[PortalData], float | datetime | None]


def _money(key: str, icon: str, value: Callable[[PortalData], float | None], state_class=SensorStateClass.TOTAL) -> Desc:
    return Desc(
        key=key, icon=icon, value=value, device_class=SensorDeviceClass.MONETARY, state_class=state_class,
        native_unit_of_measurement="HUF", suggested_display_precision=0,
    )


SENSORS = (
    _money("balance", "mdi:heart-pulse", lambda d: d.balance.free),
    _money("self_help", "mdi:hand-heart", lambda d: d.balance.self_help),
    _money("unused_tax_credit", "mdi:cash-refund", lambda d: d.balance.unused_tax_credit),
    _money("used_tax_credit", "mdi:cash-check", lambda d: d.balance.used_tax_credit, None),
    _money("payable_for_tax_credit", "mdi:cash-clock", lambda d: d.balance.payable_for_tax_credit, None),
    _money("spent_this_year", "mdi:cart", lambda d: d.balance.spent_this_year, None),
    _money("topped_up_this_year", "mdi:cash-multiple", lambda d: d.balance.topped_up_this_year, None),
    _money("last_item", "mdi:format-list-bulleted", lambda d: d.rows[0].item.amount if d.rows else None, None),
    _money("spent_this_month", "mdi:cart-outline", lambda d: d.spent, None),
    _money("topped_up_this_month", "mdi:cash-plus", lambda d: d.topped_up, None),
    _money("last_change", "mdi:swap-vertical", lambda d: d.change.amount if d.change else None, None),
    Desc(
        key="last_reading", device_class=SensorDeviceClass.TIMESTAMP, entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.read_at,
    ),
)


SHOWN = 20


def _row(row: Row) -> dict:
    item = row.item
    attrs = {"date": item.date, "amount": item.amount, "balance": row.balance, "pending": item.pending}
    return attrs | ({"name": item.name} if item.name else {})


async def async_setup_entry(hass: HomeAssistant, entry: GondiEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Szenzorok felvétele."""
    add(GondiSensor(entry.runtime_data, d) for d in SENSORS)


class GondiSensor(GondiEntity, SensorEntity):
    """Egy szenzor."""

    entity_description: Desc
    _unrecorded_attributes = frozenset({"items", "name"})  # az adatbázisba ne kerüljön

    def __init__(self, coordinator, description: Desc) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if self.entity_description.key == "last_change" and data.change:
            attrs = {"time": data.change.time.isoformat(), "balance": data.change.balance, "date": data.change.date}
            return attrs | ({"name": data.change.name} if data.change.name else {})
        if self.entity_description.key == "last_item":
            return {"items": [_row(r) for r in data.rows[:SHOWN]]}
        if self.entity_description.key == "last_reading":
            return {"ok": self.coordinator.last_update_success}
        return None
