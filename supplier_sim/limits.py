"""One supplier's hidden limits, for scoring an evaluation. Nothing else may ask for them."""

import hashlib
from decimal import Decimal
from os import environ
from pathlib import Path

from pydantic import BaseModel

from supplier_sim import profiles
from supplier_sim.personas import FILE, Aim, Style, Trick, persona

__all__ = ["Aim", "Limits", "Style", "Trick", "limits_of", "suppliers_version"]

CODE = Path(__file__).parent


class Limits(BaseModel):
    """What a supplier would never tell us."""

    style: Style
    lowest_unit_price: Decimal
    max_quantity: int | None
    tricks: list[Trick]


def limits_of(supplier_id: str, product: str) -> Limits:
    """Return a supplier's limits on one product."""
    hidden = persona(supplier_id)
    return Limits(
        style=hidden.style,
        lowest_unit_price=hidden.reservation_prices_usd[product],
        max_quantity=hidden.max_quantity,
        tricks=hidden.tricks,
    )


def suppliers_version() -> str:
    """Return a short hash of the suppliers' data and code, and of whether a model words them."""
    files = [FILE, profiles.FILE, *sorted(CODE.glob("*.py"))]
    parts = [environ.get("SIM_MODE", ""), *(file.read_text(encoding="utf-8") for file in files)]
    return hashlib.sha256("".join(parts).encode()).hexdigest()[:12]
