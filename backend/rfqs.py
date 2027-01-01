"""Correcting and approving an event's RFQ and prices."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Connection, update

from backend.candidates import Asked, Candidate, candidates_for
from backend.dependencies import (
    NEEDS_SIGN_IN,
    Database,
    RequestedPlannedEvent,
    SignedIn,
    require_manager,
)
from backend.eligibility import MIN_SUPPLIERS, shortage_refusals
from backend.event_records import PlannedEvent
from backend.event_steps import give_agents_turn
from backend.offers import PRICE_LIMITS
from backend.products import find_product
from backend.refusal import Refusal
from backend.rfq_rules import Terms, rfq_refusals
from backend.statuses import EventStatus
from backend.suggested_prices import Prices
from backend.tables import events, rfqs

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class Approval(BaseModel):
    """The RFQ and prices exactly as the category manager approves them."""

    terms: Terms
    prices: Prices
    few_suppliers_reason: Annotated[str, StringConstraints(strip_whitespace=True)] | None


@router.get("/events/{event_id}/candidates", operation_id="list_candidates")
def list_candidates(
    asked: Annotated[Asked, Query()], event: RequestedPlannedEvent, database: Database
) -> list[Candidate]:
    """List the suppliers in the event's category, with why any may not get such an RFQ."""
    return candidates_for(database, event, asked)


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
) -> None:
    """Approve an event's RFQ and prices as corrected, which hands the event to the scout."""
    require_manager(user, event.category)
    _check_terms(database, event, approval.terms)
    _check_prices(approval.prices)
    are_few = _check_suppliers(database, event, approval)
    give_agents_turn(
        database, event.id, EventStatus.WAITING_FOR_RFQ_APPROVAL, EventStatus.SHORTLISTING
    )
    database.execute(
        update(events).where(events.c.id == event.id).values(approval.prices.model_dump())
    )
    approved = approval.terms.model_dump() | {
        "few_suppliers_reason": approval.few_suppliers_reason if are_few else None,
        "approved_by": user.id,
        "approved_at": event.clock.time,
    }
    database.execute(update(rfqs).where(rfqs.c.event_id == event.id).values(approved))


def _check_terms(connection: Connection, event: PlannedEvent, terms: Terms) -> None:
    """Refuse an RFQ that breaks a rule."""
    product = find_product(connection, event.rfq.product)
    assert product  # The planner may only draft one that exists
    for refusal in rfq_refusals(terms, product, event.clock.time.date()):
        raise _refused(refusal)


def _check_prices(prices: Prices) -> None:
    """Refuse limits that are out of order. The floor is on price, and the others on total cost."""
    floor, target = prices.floor_unit_price_usd, prices.target_cost_per_unit_usd
    if not 0 < floor <= target <= prices.walk_away_cost_per_unit_usd or prices.budget_usd <= 0:
        reason = "The floor, target and walk-away limits must be above 0, and in that order"
        raise _refused(Refusal(PRICE_LIMITS, reason))


def _check_suppliers(connection: Connection, event: PlannedEvent, approval: Approval) -> bool:
    """Refuse an RFQ that too few suppliers qualify for, unless a reason says to go on.

    Return whether that reason was needed.
    """
    asked = Asked.model_validate(approval.terms.model_dump())
    candidates = candidates_for(connection, event, asked)
    qualifying = sum(1 for candidate in candidates if not candidate.refusals)
    if broken := shortage_refusals(qualifying, approval.few_suppliers_reason):
        raise _refused(*broken)
    return qualifying < MIN_SUPPLIERS


def _refused(refusal: Refusal) -> HTTPException:
    """Return the answer to an approval that breaks a policy section."""
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(refusal))
