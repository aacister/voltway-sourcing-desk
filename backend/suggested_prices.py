"""The confidential prices of a new event, suggested from what Voltway has paid lately."""

from calendar import monthrange
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.tables import purchase_orders

MONTHS = 6
WALK_AWAY = Decimal("0.95")  # Each a share of the average price paid
TARGET = Decimal("0.85")
FLOOR = Decimal("0.65")
CENT = Decimal("0.01")


class Prices(BaseModel):
    """What an event may spend, in US dollars. No supplier may learn any of it."""

    budget_usd: Decimal
    target_unit_price_usd: Decimal
    walk_away_unit_price_usd: Decimal
    floor_unit_price_usd: Decimal


def suggest_prices(
    connection: Connection, product: str, quantity: int, today: date
) -> Prices | None:
    """Return prices below the average paid in the last 6 months, or None without any orders."""
    query = select(purchase_orders.c.total_usd, purchase_orders.c.quantity).where(
        purchase_orders.c.product == product,
        purchase_orders.c.ordered_on > _months_before(today),
        purchase_orders.c.ordered_on <= today,
    )
    orders = connection.execute(query).all()
    if not orders:
        return None
    average = sum((o.total_usd for o in orders), Decimal(0)) / sum(o.quantity for o in orders)
    walk_away = _cents(average * WALK_AWAY)
    return Prices(
        budget_usd=walk_away * quantity,
        target_unit_price_usd=_cents(average * TARGET),
        walk_away_unit_price_usd=walk_away,
        floor_unit_price_usd=_cents(average * FLOOR),
    )


def _months_before(today: date) -> date:
    """Return the same day 6 months earlier, or that month's last day if it has no such day."""
    months = today.year * 12 + today.month - 1 - MONTHS
    year, month = months // 12, months % 12 + 1
    return date(year, month, min(today.day, monthrange(year, month)[1]))


def _cents(amount: Decimal) -> Decimal:
    """Round an amount to the cent."""
    return amount.quantize(CENT, ROUND_HALF_UP)
