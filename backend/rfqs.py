"""Correcting and approving an event's RFQ and prices, and choosing who receives it."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Connection, update

from backend.delivery import deliver_all
from backend.dependencies import (
    NEEDS_SIGN_IN,
    AppEngine,
    Database,
    RequestedPlannedEvent,
    SignedIn,
    require_manager,
)
from backend.eligibility import (
    HOW_MANY,
    MIN_SUPPLIERS,
    WHO_QUALIFIES,
    Need,
    needs_risk_reason,
    number_refusals,
    refusals,
)
from backend.event_clock import start_clock
from backend.event_records import PlannedEvent, find_rfq
from backend.event_steps import move_on
from backend.market_rates import find_transit_days
from backend.offers import PRICE_LIMITS
from backend.products import find_product
from backend.refusal import Refusal
from backend.rfq_message import rfq_for_suppliers
from backend.rfq_rules import Terms, rfq_refusals
from backend.statuses import EventStatus
from backend.suggested_prices import Prices
from backend.supplier_records import Supplier, find_supplier, suppliers_in
from backend.tables import events, rfqs
from backend.threads import Invitation, open_threads

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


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


class Approval(BaseModel):
    """The RFQ and prices exactly as the category manager approves them, and who to send it to."""

    terms: Terms
    prices: Prices
    few_suppliers_reason: Annotated[str, StringConstraints(strip_whitespace=True)] | None
    invitations: list[Invitation]


@router.get("/events/{event_id}/candidates", operation_id="list_candidates")
def list_candidates(
    asked: Annotated[Asked, Query()], event: RequestedPlannedEvent, database: Database
) -> list[Candidate]:
    """List the suppliers in the event's category, with why any may not get such an RFQ."""
    return _candidates(database, event, asked)


@router.post(
    "/events/{event_id}/approve-rfq",
    operation_id="approve_rfq",
    status_code=status.HTTP_204_NO_CONTENT,
)
def approve_rfq(
    approval: Approval,
    event: RequestedPlannedEvent,
    user: SignedIn,
    database: Database,
    engine: AppEngine,
    after_commit: BackgroundTasks,
) -> None:
    """Approve an event's RFQ and prices as corrected, and send it to the invited suppliers."""
    require_manager(user, event.category)
    _check_terms(database, event, approval.terms)
    _check_prices(approval.prices)
    are_few = _check_suppliers(database, event, approval)
    move_on(database, event.id, EventStatus.WAITING_FOR_RFQ_APPROVAL, EventStatus.NEGOTIATING)
    database.execute(
        update(events).where(events.c.id == event.id).values(approval.prices.model_dump())
    )
    time = start_clock(database, event.id)
    approved = approval.terms.model_dump() | {
        "few_suppliers_reason": approval.few_suppliers_reason if are_few else None,
        "approved_by": user.id,
        "approved_at": time,
    }
    database.execute(update(rfqs).where(rfqs.c.event_id == event.id).values(approved))
    rfq = rfq_for_suppliers(find_rfq(database, event.id))
    outgoing = open_threads(database, event.id, rfq, approval.invitations, time)
    after_commit.add_task(deliver_all, engine, outgoing)


def _candidates(
    connection: Connection, event: PlannedEvent, asked: Asked | Terms
) -> list[Candidate]:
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


def _check_terms(connection: Connection, event: PlannedEvent, terms: Terms) -> None:
    """Refuse an RFQ that breaks a rule."""
    product = find_product(connection, event.rfq.product)
    assert product  # The planner may only draft one that exists
    for refusal in rfq_refusals(terms, product, event.clock.time.date()):
        raise _refused(refusal)


def _check_prices(prices: Prices) -> None:
    """Refuse prices that a negotiator couldn't work within."""
    floor, target = prices.floor_unit_price_usd, prices.target_unit_price_usd
    if not 0 < floor <= target <= prices.walk_away_unit_price_usd or prices.budget_usd <= 0:
        reason = "The floor, target and walk-away prices must be above 0, and in that order"
        raise _refused(Refusal(PRICE_LIMITS, reason))


def _check_suppliers(connection: Connection, event: PlannedEvent, approval: Approval) -> bool:
    """Refuse suppliers that don't qualify. Return whether too few do, which needs a reason."""
    candidates = _candidates(connection, event, approval.terms)
    qualifying = sum(1 for candidate in candidates if not candidate.refusals)
    if qualifying == 0:
        raise _refused(Refusal(HOW_MANY, "No supplier qualifies for this RFQ"))
    are_few = qualifying < MIN_SUPPLIERS
    if are_few and not approval.few_suppliers_reason:
        reason = f"Going on when only {qualifying} qualify needs a reason"
        raise _refused(Refusal(HOW_MANY, reason))
    for refusal in number_refusals([i.supplier_id for i in approval.invitations], qualifying):
        raise _refused(refusal)
    for invitation in approval.invitations:
        _check_invitation(connection, invitation, candidates)
    return are_few


def _check_invitation(
    connection: Connection, invitation: Invitation, candidates: list[Candidate]
) -> None:
    """Refuse a supplier that doesn't qualify, or a high-risk one invited with no reason."""
    supplier = find_supplier(connection, invitation.supplier_id)
    if supplier is None:
        raise _refused(Refusal(WHO_QUALIFIES, f"There is no supplier {invitation.supplier_id}"))
    candidate = next((c for c in candidates if c.supplier.id == supplier.id), None)
    if candidate is None:
        reason = f"{supplier.name}: Supplies a different category"
        raise _refused(Refusal(WHO_QUALIFIES, reason))
    for refusal in candidate.refusals:
        raise _refused(Refusal(refusal.section, f"{supplier.name}: {refusal.reason}"))
    if candidate.needs_risk_reason and not invitation.risk_reason:
        reason = f"{supplier.name}: Inviting a high-risk supplier needs a reason"
        raise _refused(Refusal(WHO_QUALIFIES, reason))


def _refused(refusal: Refusal) -> HTTPException:
    """Return the answer to an approval that breaks a policy section."""
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(refusal))
