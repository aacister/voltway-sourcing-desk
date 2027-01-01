"""Voltway's past purchase orders, read from the database."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.tables import purchase_orders


class PurchaseOrder(BaseModel):
    """One past order."""

    id: str
    product: str
    ordered_on: date
    quantity: int
    currency: str
    unit_price: Decimal
    total_usd: Decimal
    promised_on: date
    delivered_on: date | None
    units_rejected: int | None


def orders_from(connection: Connection, supplier_id: str) -> list[PurchaseOrder]:
    """Return a supplier's orders, newest first."""
    query = (
        select(purchase_orders)
        .where(purchase_orders.c.supplier_id == supplier_id)
        .order_by(purchase_orders.c.ordered_on.desc(), purchase_orders.c.id.desc())
    )
    return [PurchaseOrder.model_validate(row) for row in connection.execute(query).mappings()]
