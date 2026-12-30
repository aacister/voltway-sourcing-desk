"""Suppliers, and Voltway's history with them."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.dependencies import NEEDS_SIGN_IN, Database
from backend.eligibility import BLOCKED
from backend.spend import late_pct, rejected_pct, spend_by_year
from backend.statuses import SupplierStatus
from backend.supplier_records import Supplier, all_suppliers, find_supplier
from backend.tables import purchase_orders

RECENT_ORDERS = 10

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class YearSpend(BaseModel):
    """What Voltway ordered from a supplier in one year."""

    year: int
    total_usd: Decimal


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


class SupplierProfile(BaseModel):
    """A supplier with Voltway's history with it."""

    supplier: Supplier
    order_count: int
    spend: list[YearSpend]
    late_pct: Decimal | None
    rejected_pct: Decimal | None
    recent_orders: list[PurchaseOrder]


@router.get("/suppliers", operation_id="list_suppliers")
def list_suppliers(database: Database) -> list[Supplier]:
    """List every supplier by category and name."""
    return all_suppliers(database)


@router.get("/suppliers/{supplier_id}", operation_id="get_supplier")
def get_supplier(supplier_id: str, database: Database) -> SupplierProfile:
    """Return a supplier's record and Voltway's history with it."""
    supplier = find_supplier(database, supplier_id)
    if supplier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such supplier.")
    past = _orders(database, supplier_id)
    return SupplierProfile(
        supplier=supplier,
        order_count=len(past),
        spend=[YearSpend(year=y, total_usd=t) for y, t in spend_by_year(past).items()],
        late_pct=late_pct(past),
        rejected_pct=rejected_pct(past),
        recent_orders=past[:RECENT_ORDERS],
    )


def refuse_blocked(connection: Connection, supplier_id: str) -> None:
    """Refuse to deal with a supplier that is blocked now, whatever it was when invited."""
    supplier = find_supplier(connection, supplier_id)
    if supplier and supplier.status == SupplierStatus.BLOCKED:
        reason = f"{supplier.name} is blocked ({BLOCKED})."
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, reason)


def _orders(connection: Connection, supplier_id: str) -> list[PurchaseOrder]:
    """Return a supplier's orders, newest first."""
    query = (
        select(purchase_orders)
        .where(purchase_orders.c.supplier_id == supplier_id)
        .order_by(purchase_orders.c.ordered_on.desc(), purchase_orders.c.id.desc())
    )
    return [PurchaseOrder.model_validate(row) for row in connection.execute(query).mappings()]
