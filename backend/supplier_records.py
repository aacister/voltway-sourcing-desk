"""Suppliers' records, read from the database."""

from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.statuses import SupplierStatus
from backend.tables import suppliers


class Ratings(BaseModel):
    """A supplier's ratings, from 1 to 5."""

    quality: float
    delivery: float
    communication: float


class Supplier(BaseModel):
    """A supplier's record."""

    id: str
    name: str
    category: str
    city: str
    country: str
    currency: str
    incoterm: str
    certifications: list[str]
    monthly_capacity: int
    min_order_quantity: int
    lead_time_days: int
    payment_terms_days: int
    defect_rate_pct: Decimal
    risk_score: int
    status: SupplierStatus
    supplier_since: int
    ratings: Ratings
    contact_email: str


def all_suppliers(connection: Connection) -> list[Supplier]:
    """Return every supplier by category and name."""
    query = select(suppliers).order_by(suppliers.c.category, suppliers.c.name)
    return [Supplier.model_validate(row) for row in connection.execute(query).mappings()]


def suppliers_in(connection: Connection, category: str) -> list[Supplier]:
    """Return a category's suppliers by name."""
    query = select(suppliers).where(suppliers.c.category == category).order_by(suppliers.c.name)
    return [Supplier.model_validate(row) for row in connection.execute(query).mappings()]


def find_supplier(connection: Connection, supplier_id: str) -> Supplier | None:
    """Return a supplier, or None."""
    query = select(suppliers).where(suppliers.c.id == supplier_id)
    row = connection.execute(query).mappings().one_or_none()
    return Supplier.model_validate(row) if row else None
