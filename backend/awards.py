"""What only a person can decide: who gets the order, or that nobody does."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import insert

from backend.comparison_records import ComparedOffer
from backend.dependencies import NEEDS_SIGN_IN, Database, RequestedEvent, SignedIn
from backend.event_records import Event
from backend.event_steps import end_without_award, move_on
from backend.statuses import EventStatus
from backend.suppliers import refuse_blocked
from backend.tables import awards
from backend.users import User
from backend.written import Reason, Written

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class Award(BaseModel):
    """The supplier to award to, with the reasons that some awards need."""

    supplier_id: str
    reason: Written | None
    sole_source_reason: Written | None


@router.post(
    "/events/{event_id}/award",
    operation_id="approve_award",
    status_code=status.HTTP_204_NO_CONTENT,
)
def approve_award(award: Award, event: RequestedEvent, user: SignedIn, database: Database) -> None:
    """Award an event to a supplier with a final offer, within the person's limit."""
    _require_overseer(user, event)
    if event.status != EventStatus.WAITING_FOR_AWARD:
        raise HTTPException(status.HTTP_409_CONFLICT, "This event isn't waiting for an award.")
    offer = _final_offer(event, award.supplier_id)
    if not user.may_spend(offer.price):
        reason = f"A price of ${offer.price:,} is over your approval limit (POL-1.3)."
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    refuse_blocked(database, award.supplier_id)
    is_against = not event.recommendation or event.recommendation.supplier_id != award.supplier_id
    if is_against and not award.reason:
        raise _refused("An award that wasn't recommended needs a reason.")
    if event.is_sole_source and not award.sole_source_reason:
        raise _refused("An award after negotiating with one supplier needs a reason (POL-6.4).")
    move_on(database, event.id, EventStatus.WAITING_FOR_AWARD, EventStatus.DONE)
    database.execute(
        insert(awards).values(
            event_id=event.id,
            thread_id=offer.thread_id,
            reason=award.reason if is_against else None,
            sole_source_reason=award.sole_source_reason if event.is_sole_source else None,
            approved_by=user.id,
            approved_at=event.clock.time,
        )
    )


@router.post(
    "/events/{event_id}/end", operation_id="end_event", status_code=status.HTTP_204_NO_CONTENT
)
def end_event(why: Reason, event: RequestedEvent, user: SignedIn, database: Database) -> None:
    """End an event without an award, along with anything still running on it."""
    _require_overseer(user, event)
    end_without_award(database, event.id, user.id, why.reason)


def _require_overseer(user: User, event: Event) -> None:
    """Refuse anyone but the category's manager and the procurement director."""
    if not user.oversees(event.category):
        reason = "Only the category's manager or the procurement director may do this."
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)


def _final_offer(event: Event, supplier_id: str) -> ComparedOffer:
    """Return a supplier's final offer, or refuse an award to one without."""
    offer = next((offer for offer in event.offers if offer.supplier_id == supplier_id), None)
    if offer is None:
        raise _refused("This supplier made no final offer.")
    return offer


def _refused(reason: str) -> HTTPException:
    """Return the answer to an award that breaks a rule."""
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, reason)
