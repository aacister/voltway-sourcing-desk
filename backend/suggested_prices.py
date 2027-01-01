"""An event's confidential limits, suggested from what Voltway has paid lately."""

from calendar import monthrange
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.cost_rates import find_cost_rates
from backend.supplier_records import all_suppliers
from backend.tables import purchase_orders
from backend.tco import cost_per_unit

MONTHS = 6
WALK_AWAY = Decimal("0.95")  # Of the average total cost
TARGET = Decimal("0.85")  # Of the average total cost
FLOOR = Decimal("0.65")  # Of the average price, as a floor is on price alone
CENT = Decimal("0.01")


class Prices(BaseModel):
    """What an event may spend, in US dollars. No supplier may learn any of it."""

    budget_usd: Decimal
    target_cost_per_unit_usd: Decimal
    walk_away_cost_per_unit_usd: Decimal
    floor_unit_price_usd: Decimal


class PaidLately(NamedTuple):
    """Averages of a product's recent orders, for one unit, weighted by quantity."""

    price: Decimal
    cost: Decimal  # In total, at today's duty and freight


def paid_lately(connection: Connection, product: str, today: date) -> PaidLately | None:
    """Return what a product cost on average over the last 6 months, or None without any orders."""
    query = select(purchase_orders).where(
        purchase_orders.c.product == product,
        purchase_orders.c.ordered_on > _months_before(today),
        purchase_orders.c.ordered_on <= today,
    )
    orders = connection.execute(query).all()
    if not orders:
        return None
    sold_by = {order.supplier_id for order in orders}
    sellers = {s.id: s for s in all_suppliers(connection) if s.id in sold_by}
    costs = {
        id_: find_cost_rates(connection, seller, product, today).costs
        for id_, seller in sellers.items()
    }
    units = sum(order.quantity for order in orders)
    price = cost = Decimal(0)
    for order in orders:
        unit_price, seller = order.total_usd / order.quantity, order.supplier_id
        terms = sellers[seller].incoterm, order.payment_terms_days
        price += order.total_usd
        cost += order.quantity * cost_per_unit(unit_price, *terms, costs[seller])
    return PaidLately(price / units, cost / units)


def suggest_prices(
    connection: Connection, product: str, quantity: int, today: date
) -> Prices | None:
    """Return limits below what was paid lately, or None without any orders."""
    paid = paid_lately(connection, product, today)
    if paid is None:
        return None
    walk_away = _cents(paid.cost * WALK_AWAY)
    return Prices(
        budget_usd=walk_away * quantity,
        target_cost_per_unit_usd=_cents(paid.cost * TARGET),
        walk_away_cost_per_unit_usd=walk_away,
        floor_unit_price_usd=_cents(paid.price * FLOOR),
    )


def with_usual_extras(price: Decimal, paid: PaidLately) -> Decimal:
    """Turn a limit on price into one on total cost, by adding the usual extras."""
    return _cents(price * paid.cost / paid.price)


def _months_before(today: date) -> date:
    """Return the same day 6 months earlier, or that month's last day if it has no such day."""
    months = today.year * 12 + today.month - 1 - MONTHS
    year, month = months // 12, months % 12 + 1
    return date(year, month, min(today.day, monthrange(year, month)[1]))


def _cents(amount: Decimal) -> Decimal:
    """Round an amount to the cent."""
    return amount.quantize(CENT, ROUND_HALF_UP)
