"""Equipment lists shared by the IT overview and the inventory register."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from lifecycle import WARNING_DAYS, Lifecycle, evaluate_lifecycle
from planning import Item


@dataclass(frozen=True)
class DeviceRow:
    """Pair a saved device with its lifecycle evaluated on the list's reference date."""

    item: Item
    lifecycle: Lifecycle


def inventory_rows(items: Iterable[Item], as_of: date) -> list[DeviceRow]:
    """Evaluate each device once. The register may also supply retired equipment."""
    return [
        DeviceRow(item, evaluate_lifecycle(item, as_of))
        for item in items if item.record_type == "equipment"
    ]


def equipment_groups(items: Iterable[Item], as_of: date) -> dict[str, list[DeviceRow]]:
    """Build each card from its actual matches. A device may appear on several cards."""
    active = inventory_rows((item for item in items if item.lifecycle_status != "Retired"), as_of)
    groups = {"active": active, "replacement": [], "warranty": [], "support": [], "quote": []}
    for row in active:
        life = row.lifecycle
        # A deliberate IT deferral takes precedence over an earlier policy anniversary.
        if life.forecast_date and (date.fromisoformat(life.forecast_date) - as_of).days <= WARNING_DAYS:
            groups["replacement"].append(row)
        if life.warranty_flag == "Due soon":
            groups["warranty"].append(row)
        if life.support_flag == "Expired":
            groups["support"].append(row)
        if row.item.replacement_cost_cents is None:
            groups["quote"].append(row)
    return groups


def _purchased(row: DeviceRow) -> str | None:
    # A future purchase has no current age. The date breaks ties within a year.
    return row.item.purchase_date if row.lifecycle.age_years is not None else None


SORT_OPTIONS = {
    "Device ID": (lambda row: row.item.item_id, False),
    "Device name": (lambda row: row.item.name.casefold(), False),
    "Age · oldest first": (_purchased, False),
    "Age · newest first": (_purchased, True),
    "Purchase price · highest first": (lambda row: row.item.purchase_price_cents, True),
    "Purchase price · lowest first": (lambda row: row.item.purchase_price_cents, False),
    "Replacement date · earliest first": (lambda row: row.lifecycle.forecast_date, False),
    "Replacement date · latest first": (lambda row: row.lifecycle.forecast_date, True),
}


def sort_inventory(rows: Iterable[DeviceRow], order: str) -> list[DeviceRow]:
    """Keep unknowns last in both directions and break ties by device ID."""
    value, descending = SORT_OPTIONS[order]
    known, unknown = [], []
    for row in sorted(rows, key=lambda r: r.item.item_id):
        if value(row) is None:
            unknown.append(row)
        else:
            known.append(row)
    return sorted(known, key=value, reverse=descending) + unknown
