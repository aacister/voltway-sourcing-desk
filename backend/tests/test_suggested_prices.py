"""Tests of suggesting a new event's prices."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Connection, Engine, insert

from backend.suggested_prices import suggest_prices
from backend.tables import products, purchase_orders

CELL = "test-cell"


def _order(connection: Connection, id_: str, on: date, quantity: int, total: str) -> None:
    """Record a purchase order, made in some other currency."""
    order = {
        "id": id_,
        "supplier_id": "kestrel-cells",
        "category": "battery_cells",
        "product": CELL,
        "ordered_on": on,
        "quantity": quantity,
        "currency": "CNY",
        "unit_price": Decimal("99.00"),
        "fx_week": on,
        "fx_units_per_usd": Decimal("7.1"),
        "total_usd": Decimal(total),
        "payment_terms_days": 30,
        "promised_on": on,
    }
    connection.execute(insert(purchase_orders).values(order))


def _add_weightless_product(connection: Connection) -> None:
    """Add the product to the spec library, with no freight to work out."""
    product = {
        "code": CELL,
        "spec_id": "SPEC-99",
        "name": "Test cell",
        "category": "battery_cells",
        "specs": {},
        "certifications": [],
        "chargeable_weight_kg": Decimal(0),
    }
    connection.execute(insert(products).values(product))


def test_prices_come_from_the_last_6_months_weighted_by_quantity(seeded: Engine) -> None:
    """(3,000 + 400) / (1,000 + 100) = 3.0909 a cell, paid in dollars.

    Duty, quality risk and net 30 days make that 3.0909 x 1.285425 = 3.9731 in total.
    """
    with seeded.begin() as connection:
        _add_weightless_product(connection)
        _order(connection, "a", date(2026, 7, 1), 1000, "3000.00")
        _order(connection, "b", date(2026, 12, 31), 100, "400.00")
        _order(connection, "too-old", date(2026, 6, 30), 1000, "9000.00")
        _order(connection, "later", date(2027, 1, 1), 1000, "9000.00")
        prices = suggest_prices(connection, CELL, 20000, date(2026, 12, 31))
    assert prices
    assert prices.walk_away_cost_per_unit_usd == Decimal("3.77")  # 3.77448
    assert prices.target_cost_per_unit_usd == Decimal("3.38")  # 3.37717
    assert prices.floor_unit_price_usd == Decimal("2.01")  # 2.00909
    assert prices.budget_usd == Decimal("75400.00")


@pytest.mark.parametrize("today", [date(2026, 12, 31), date(2027, 8, 31)])
def test_without_lately_paid_prices_the_manager_sets_them(seeded: Engine, today: date) -> None:
    with seeded.connect() as connection:
        assert suggest_prices(connection, CELL, 1, today) is None
