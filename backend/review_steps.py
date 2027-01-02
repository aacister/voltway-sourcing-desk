"""Moves the review of an award on: starts it, stops it and ends it."""

from decimal import Decimal
from uuid import uuid4

from sqlalchemy import Connection, exists, insert, select, update

from backend.comparison_records import ComparedOffer
from backend.real_events import IS_REAL
from backend.statuses import EventStatus, ReviewStatus
from backend.tables import events, reviews

CLOSE = Decimal("0.02")  # Of the lowest total


def start_if_due(
    connection: Connection, event_id: str, offers: list[ComparedOffer], recommended: str | None
) -> None:
    """Start a review of a real event's award if it is a close call, or not for the first offer."""
    is_close = len(offers) > 1 and offers[1].more_than_first <= CLOSE * offers[0].total
    is_real = select(events.c.id).where(events.c.id == event_id, IS_REAL)
    is_due = bool(offers) and (is_close or recommended != offers[0].supplier_id)
    if is_due and connection.execute(is_real).first():
        start(connection, event_id, None)


def start(connection: Connection, event_id: str, asked_by: str | None) -> bool:
    """Start a review while the award is awaited, and return whether there was none before."""
    awaits = exists().where(
        events.c.id == event_id, events.c.status == EventStatus.WAITING_FOR_AWARD
    )
    has_one = exists().where(reviews.c.event_id == event_id)
    if not connection.execute(select(awaits & ~has_one)).scalar_one():
        return False
    record = {
        "id": str(uuid4()),
        "event_id": event_id,
        "status": ReviewStatus.RUNNING,
        "run": 1,
        "asked_by": asked_by,
    }
    connection.execute(insert(reviews).values(record))
    return True


def try_review_again(connection: Connection, event_id: str) -> bool:
    """Let a review that stopped take its turn afresh, and return whether it had stopped."""
    stopped = (reviews.c.event_id == event_id, reviews.c.status == ReviewStatus.STOPPED)
    afresh = {
        "status": ReviewStatus.RUNNING,
        "run": reviews.c.run + 1,
        "stop_reason": None,
        "asked_at": None,
    }
    return connection.execute(update(reviews).where(*stopped).values(afresh)).rowcount == 1


def move_review(
    connection: Connection, review_id: str, to: ReviewStatus, stop_reason: str | None = None
) -> None:
    """Stop or end a review that is running."""
    running = (reviews.c.id == review_id, reviews.c.status == ReviewStatus.RUNNING)
    change = {"status": to, "stop_reason": stop_reason}
    connection.execute(update(reviews).where(*running).values(change))


def close_review(connection: Connection, event_id: str) -> None:
    """Leave an event's review unfinished, as the event no longer waits for its award."""
    still_open = reviews.c.status.in_((ReviewStatus.RUNNING, ReviewStatus.STOPPED))
    unfinished = update(reviews).where(reviews.c.event_id == event_id, still_open)
    connection.execute(unfinished.values(status=ReviewStatus.NOT_FINISHED, stop_reason=None))
