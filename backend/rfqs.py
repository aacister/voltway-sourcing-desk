"""Choosing who receives an event's RFQ."""

from fastapi import APIRouter
from pydantic import BaseModel

from backend.dependencies import NEEDS_SIGN_IN, Database, RequestedEvent
from backend.eligibility import Need, Refusal, needs_risk_reason, refusals
from backend.supplier_records import Supplier, suppliers_in

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class Candidate(BaseModel):
    """A supplier in the event's category, and anything that rules it out."""

    supplier: Supplier
    needs_risk_reason: bool
    refusals: list[Refusal]


@router.get("/events/{event_id}/candidates", operation_id="list_candidates")
def list_candidates(event: RequestedEvent, database: Database) -> list[Candidate]:
    """List the suppliers in the event's category, with why any may not be invited."""
    need = Need(event.category, event.rfq.quantity, event.rfq.required_certifications)
    return [
        Candidate(
            supplier=supplier,
            needs_risk_reason=needs_risk_reason(supplier),
            refusals=refusals(supplier, need),
        )
        for supplier in suppliers_in(database, event.category)
    ]
