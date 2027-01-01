"""The products that Voltway buys, as the spec library describes them."""

from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.tables import products


class Product(BaseModel):
    """A product, with its standard specification and the certifications it always needs."""

    code: str
    name: str
    category: str
    specs: dict[str, Any]
    certifications: list[str]
    chargeable_weight_kg: Decimal


def find_product(connection: Connection, code: str) -> Product | None:
    """Return a product, or None if Voltway doesn't buy it."""
    row = connection.execute(select(products).where(products.c.code == code)).mappings()
    found = row.one_or_none()
    return Product.model_validate(found) if found else None
