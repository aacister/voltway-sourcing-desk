"""Asking for a review of an award, and letting one that stopped try again."""

from fastapi import APIRouter, HTTPException, status

from backend.dependencies import (
    NEEDS_SIGN_IN,
    Database,
    RequestedEvent,
    SignedIn,
    require_overseer,
)
from backend.event_lock import lock_event
from backend.review_steps import start, try_review_again

router = APIRouter(prefix="/events/{event_id}/review", dependencies=[NEEDS_SIGN_IN])


@router.post("", operation_id="ask_for_review", status_code=status.HTTP_204_NO_CONTENT)
def ask_for_review(event: RequestedEvent, user: SignedIn, database: Database) -> None:
    """Start a review of an event's award."""
    require_overseer(user, event.category)
    if not event.offers:
        raise HTTPException(status.HTTP_409_CONFLICT, "There is no final offer to review.")
    lock_event(database, event.id)
    if not start(database, event.id, user.id):
        reason = "There is one review of each award, while the event waits for it."
        raise HTTPException(status.HTTP_409_CONFLICT, reason)


@router.post("/try-again", operation_id="try_review_again", status_code=status.HTTP_204_NO_CONTENT)
def try_again(event: RequestedEvent, user: SignedIn, database: Database) -> None:
    """Let a review that stopped carry on from the turn it stopped at."""
    require_overseer(user, event.category)
    lock_event(database, event.id)
    if not try_review_again(database, event.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "This review hasn't stopped.")
