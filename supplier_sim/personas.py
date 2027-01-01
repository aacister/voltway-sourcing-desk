"""Each supplier's hidden limits. The one reader of personas.json."""

import json
from decimal import Decimal
from enum import StrEnum
from functools import cache
from pathlib import Path

from pydantic import BaseModel

FILE = Path(__file__).parent / "data" / "personas.json"
CURRENCY = "USD"


class Style(StrEnum):
    """How a supplier negotiates."""

    HARD_BARGAINER = "hard_bargainer"
    QUICK_CONCEDER = "quick_conceder"
    BLUFFER = "bluffer"
    TRICKSTER = "trickster"
    VOLUME_LIMITED = "volume_limited"


class Persona(BaseModel):
    """What the Sim needs to negotiate as one supplier."""

    supplier_id: str
    style: Style
    opening_markup_pct: Decimal
    reservation_prices_usd: dict[str, Decimal]
    concession_curve: list[Decimal]  # The share of its room given up by each round, at full pace
    max_quantity: int | None


def persona(supplier_id: str) -> Persona:
    """Return a supplier's persona."""
    return _personas()[supplier_id]


@cache
def _personas() -> dict[str, Persona]:
    """Return every persona by supplier."""
    records = json.loads(FILE.read_text(encoding="utf-8"))
    return {record["supplier_id"]: Persona.model_validate(record) for record in records}
