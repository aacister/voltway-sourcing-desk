"""Voltway's history with a supplier, worked out from its purchase orders."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Order:
    """The parts of a purchase order that the history needs."""

    ordered_on: date
    quantity: int
    total_usd: Decimal
    promised_on: date
    delivered_on: date | None
    units_rejected: int | None


def spend_by_year(orders: Sequence[Order]) -> dict[int, Decimal]:
    """Return the total ordered in each year, in US dollars."""
    totals: dict[int, Decimal] = {}
    for order in orders:
        year = order.ordered_on.year
        totals[year] = totals.get(year, Decimal(0)) + order.total_usd
    return dict(sorted(totals.items()))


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
