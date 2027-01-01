"""Suppliers, and Voltway's history with them."""

from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Connection

from backend.dependencies import NEEDS_SIGN_IN, Database
from backend.eligibility import blocked_refusal
from backend.order_records import PurchaseOrder, orders_from
from backend.spend import late_pct, rejected_pct, spend_by_year
from backend.supplier_records import Supplier, all_suppliers, find_supplier

RECENT_ORDERS = 10

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class YearSpend(BaseModel):
    """What Voltway ordered from a supplier in one year."""

    year: int
    total_usd: Decimal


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
    past = orders_from(database, supplier_id)
    return SupplierProfile(
        supplier=supplier,
        order_count=len(past),
        spend=[YearSpend(year=y, total_usd=t) for y, t in spend_by_year(past).items()],
        late_pct=late_pct(past),
        rejected_pct=rejected_pct(past),
        recent_orders=past[:RECENT_ORDERS],
    )


def refuse_blocked(connection: Connection, supplier_id: str) -> None:
    """Refuse to deal with a supplier that is blocked."""
    supplier = find_supplier(connection, supplier_id)
    refusal = supplier and blocked_refusal(supplier)
    if refusal:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(refusal))
