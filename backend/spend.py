"""Voltway's history with a supplier, worked out from its purchase orders."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol


class Order(Protocol):
    """The parts of a purchase order that the history needs."""

    @property
    def ordered_on(self) -> date: ...
    @property
    def quantity(self) -> int: ...
    @property
    def total_usd(self) -> Decimal: ...
    @property
    def promised_on(self) -> date: ...
    @property
    def delivered_on(self) -> date | None: ...
    @property
    def units_rejected(self) -> int | None: ...


def spend_by_year(orders: Sequence[Order]) -> dict[int, Decimal]:
    """Return the total ordered in each year, in US dollars."""
    totals: dict[int, Decimal] = {}
    for order in orders:
        year = order.ordered_on.year
        totals[year] = totals.get(year, Decimal(0)) + order.total_usd
    return dict(sorted(totals.items()))


def average_price_by_year(orders: Sequence[Order]) -> dict[int, Decimal]:
    """Return the average price of a unit ordered in each year, in US dollars."""
    units: dict[int, int] = {}
    for order in orders:
        units[order.ordered_on.year] = units.get(order.ordered_on.year, 0) + order.quantity
    spent = spend_by_year(orders)
    return {year: (spent[year] / units[year]).quantize(Decimal("0.01")) for year in spent}


def late_pct(orders: Sequence[Order]) -> Decimal | None:
    """Return the percentage of delivered orders that arrived late, or None if none has arrived."""
    late = [o.delivered_on > o.promised_on for o in orders if o.delivered_on]
    return _percentage(sum(late), len(late), "0.1")


def rejected_pct(orders: Sequence[Order]) -> Decimal | None:
    """Return the percentage of delivered units rejected, or None if none has arrived."""
    delivered = [o for o in orders if o.units_rejected is not None]
    rejected = sum(o.units_rejected or 0 for o in delivered)
    return _percentage(rejected, sum(o.quantity for o in delivered), "0.01")


def _percentage(part: int, whole: int, precision: str) -> Decimal | None:
    """Return part as a percentage of whole, or None if there is no whole."""
    return (Decimal(100 * part) / whole).quantize(Decimal(precision)) if whole else None
