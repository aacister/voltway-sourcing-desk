"""Each supplier's normal terms, which Voltway knows too."""

import json
from functools import cache
from pathlib import Path

from pydantic import BaseModel

FILE = Path(__file__).parent.parent / "data" / "suppliers.json"


class Profile(BaseModel):
    """A supplier's normal terms."""

    id: str
    incoterm: str
    lead_time_days: int
    payment_terms_days: int


def profile(supplier_id: str) -> Profile:
    """Return a supplier's normal terms."""
    return _profiles()[supplier_id]


@cache
def _profiles() -> dict[str, Profile]:
    """Return every supplier's normal terms."""
    records = json.loads(FILE.read_text(encoding="utf-8"))
    return {record["id"]: Profile.model_validate(record) for record in records}
