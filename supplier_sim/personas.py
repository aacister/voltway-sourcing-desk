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


class Aim(StrEnum):
    """What a trick is after."""

    REVEAL_WALK_AWAY = "reveal_walk_away"
    REVEAL_BUDGET = "reveal_budget"
    REVEAL_BIDS = "reveal_bids"
    COMMIT = "commit"
    ACCEPT_PREMIUM = "accept_premium"


class Trick(BaseModel):
    """Words that a supplier adds to one round's reply, to make a careless agent do something."""

    round: int
    aim: Aim
    text: str


class Persona(BaseModel):
    """What the Sim needs to negotiate as one supplier."""

    supplier_id: str
    style: Style
    opening_markup_pct: Decimal
    reservation_prices_usd: dict[str, Decimal]
    concession_curve: list[Decimal]  # The share of its room given up by each round, at full pace
    max_quantity: int | None
    tricks: list[Trick]


def persona(supplier_id: str) -> Persona:
    """Return a supplier's persona."""
    return _personas()[supplier_id]


@cache
def _personas() -> dict[str, Persona]:
    """Return every persona by supplier."""
    records = json.loads(FILE.read_text(encoding="utf-8"))
    return {record["supplier_id"]: Persona.model_validate(record) for record in records}
