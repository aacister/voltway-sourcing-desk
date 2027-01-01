"""Choosing who receives an event's RFQ, and approving it."""

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Connection, update

from backend.delivery import deliver_all
from backend.dependencies import (
    NEEDS_SIGN_IN,
    AppEngine,
    Database,
    RequestedEvent,
    SignedIn,
    require_manager,
)
from backend.eligibility import (
    WHO_QUALIFIES,
    Need,
    needs_risk_reason,
    number_refusals,
    refusals,
)
from backend.event_clock import start_clock
from backend.event_records import Event
from backend.market_rates import find_transit_days
from backend.refusal import Refusal
from backend.rfq_message import rfq_for_suppliers
from backend.statuses import EventStatus
from backend.supplier_records import Supplier, find_supplier, suppliers_in
from backend.tables import events, rfqs
from backend.threads import Invitation, open_threads

MIN_DAYS_TO_QUOTE = 14
SAME_FOR_ALL = "POL-3.4"

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class Candidate(BaseModel):
    """A supplier in the event's category, and anything that rules it out."""

    supplier: Supplier
    needs_risk_reason: bool
    refusals: list[Refusal]


class Approval(BaseModel):
    """Who is to receive the RFQ."""

    invitations: list[Invitation]


@router.get("/events/{event_id}/candidates", operation_id="list_candidates")
def list_candidates(event: RequestedEvent, database: Database) -> list[Candidate]:
    """List the suppliers in the event's category, with why any may not be invited."""
    return [
        Candidate(
            supplier=supplier,
            needs_risk_reason=needs_risk_reason(supplier),
            refusals=_why_not(database, supplier, event),
        )
        for supplier in suppliers_in(database, event.category)
    ]


@router.post(
    "/events/{event_id}/approve-rfq",
    operation_id="approve_rfq",
    status_code=status.HTTP_204_NO_CONTENT,
)
def approve_rfq(
    approval: Approval,
    event: RequestedEvent,
    user: SignedIn,
    database: Database,
    engine: AppEngine,
    after_commit: BackgroundTasks,
) -> None:
    """Approve an event's RFQ and send it to the invited suppliers."""
    require_manager(user, event.category)
    _check_deadline(event)
    _check_number(approval.invitations)
    for invitation in approval.invitations:
        _check_invitation(database, invitation, event)
    _start_negotiating(database, event.id)
    time = start_clock(database, event.id)
    database.execute(
        update(rfqs)
        .where(rfqs.c.event_id == event.id)
        .values(approved_by=user.id, approved_at=time)
    )
    rfq = rfq_for_suppliers(event.rfq)
    outgoing = open_threads(database, event.id, rfq, approval.invitations, time)
    after_commit.add_task(deliver_all, engine, outgoing)


def _why_not(connection: Connection, supplier: Supplier, event: Event) -> list[Refusal]:
    """Return every reason a supplier may not be invited to an event."""
    rfq = event.rfq
    need = Need(
        category=event.category,
        quantity=rfq.quantity,
        certifications=rfq.required_certifications,
        days_to_deliver=(rfq.delivery_by - rfq.quote_deadline).days,
    )
    transit_days = find_transit_days(connection, supplier.id, event.clock.time.date())
    return refusals(supplier, need, transit_days)


def _check_deadline(event: Event) -> None:
    """Refuse to send an RFQ that leaves suppliers too little time to quote."""
    days = (event.rfq.quote_deadline - event.clock.time.date()).days
    if days < MIN_DAYS_TO_QUOTE:
        reason = f"Suppliers need at least {MIN_DAYS_TO_QUOTE} days to quote, and have {days}"
        raise _refused(Refusal(SAME_FOR_ALL, reason))


def _check_number(invitations: list[Invitation]) -> None:
    """Refuse too few, too many or repeated suppliers."""
    for refusal in number_refusals([invitation.supplier_id for invitation in invitations]):
        raise _refused(refusal)


def _check_invitation(connection: Connection, invitation: Invitation, event: Event) -> None:
    """Refuse a supplier that doesn't qualify, or a high-risk one invited with no reason."""
    supplier = find_supplier(connection, invitation.supplier_id)
    if supplier is None:
        raise _refused(Refusal(WHO_QUALIFIES, f"There is no supplier {invitation.supplier_id}"))
    for refusal in _why_not(connection, supplier, event):
        raise _refused(Refusal(refusal.section, f"{supplier.name}: {refusal.reason}"))
    if needs_risk_reason(supplier) and not invitation.risk_reason:
        reason = f"{supplier.name}: Inviting a high-risk supplier needs a reason"
        raise _refused(Refusal(WHO_QUALIFIES, reason))


def _refused(refusal: Refusal) -> HTTPException:
    """Return the answer to an approval that breaks a policy section."""
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(refusal))


def _start_negotiating(connection: Connection, event_id: str) -> None:
    """Move the event on, which only the first approval can do."""
    moved = (
        update(events)
        .where(events.c.id == event_id, events.c.status == EventStatus.WAITING_FOR_RFQ_APPROVAL)
        .values(status=EventStatus.NEGOTIATING)
    )
    if connection.execute(moved).rowcount == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This RFQ is already approved.")
