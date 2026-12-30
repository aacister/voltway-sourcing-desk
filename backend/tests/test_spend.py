"""Tests of a supplier's history."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from backend.spend import late_pct, rejected_pct, spend_by_year

PROMISED = date(2026, 3, 1)


@dataclass(frozen=True)
class Order:
    """A purchase order."""

    ordered_on: date
    quantity: int
    total_usd: Decimal
    promised_on: date
    delivered_on: date | None
    units_rejected: int | None


def order(
    year: int, total: str, delivered_on: date | None = PROMISED, rejected: int | None = 0
) -> Order:
    """Return an order of 100 units."""
    return Order(date(year, 1, 15), 100, Decimal(total), PROMISED, delivered_on, rejected)


def test_spend_is_totalled_by_year_in_order() -> None:
    orders = [order(2026, "10.10"), order(2025, "5.00"), order(2026, "0.20")]
    totals = spend_by_year(orders)
    assert list(totals.items()) == [(2025, Decimal("5.00")), (2026, Decimal("10.30"))]


def test_only_delivered_orders_count() -> None:
    late = order(2026, "1", date(2026, 3, 2), rejected=2)
    on_time = order(2026, "1")
    waiting = order(2026, "1", delivered_on=None, rejected=None)
    assert late_pct([late, on_time, on_time, waiting]) == Decimal("33.3")
    assert rejected_pct([late, on_time, on_time, waiting]) == Decimal("0.67")


def test_no_deliveries_gives_no_percentage() -> None:
    waiting = order(2026, "1", delivered_on=None, rejected=None)
    assert late_pct([waiting]) is None
    assert rejected_pct([waiting]) is None
