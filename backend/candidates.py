"""The suppliers that could be invited to an event, and why any may not be."""

from datetime import date

from pydantic import BaseModel
from sqlalchemy import Connection

from backend.eligibility import Need, needs_risk_reason, refusals
from backend.event_records import PlannedEvent
from backend.market_rates import find_transit_days
from backend.refusal import Refusal
from backend.supplier_records import Supplier, suppliers_in


class Asked(BaseModel):
    """The parts of an RFQ that decide who qualifies."""

    quantity: int
    required_certifications: list[str] = []  # A query can't carry an empty list
    delivery_by: date
    quote_deadline: date


class Candidate(BaseModel):
    """A supplier in the event's category, and anything that rules it out."""

    supplier: Supplier
    needs_risk_reason: bool
    refusals: list[Refusal]


def candidates_for(connection: Connection, event: PlannedEvent, asked: Asked) -> list[Candidate]:
    """Return each supplier in the event's category, with why it may not be invited."""
    need = Need(
        category=event.category,
        quantity=asked.quantity,
        certifications=asked.required_certifications,
        days_to_deliver=(asked.delivery_by - asked.quote_deadline).days,
    )
    today = event.clock.time.date()
    return [
        Candidate(
            supplier=supplier,
            needs_risk_reason=needs_risk_reason(supplier),
            refusals=refusals(supplier, need, find_transit_days(connection, supplier.id, today)),
        )
        for supplier in suppliers_in(connection, event.category)
    ]
