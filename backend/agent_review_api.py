"""The operations on the review of an award that only Voltway's agents may call."""

from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import Connection, RowMapping, insert, select

from backend.api_key import NEEDS_AGENT_KEY
from backend.clock import now
from backend.dependencies import Database
from backend.event_lock import lock_event
from backend.event_records import PlannedEvent, find_event
from backend.model_calls import Role, record_call
from backend.review_input import MAX_TURNS, specialist_input
from backend.review_records import TurnWork, next_specialist, spent_on_review, turns_of
from backend.review_rules import turn_refusals
from backend.review_steps import move_review
from backend.statuses import ReviewStatus, Specialist
from backend.submissions import answer_to_try
from backend.tables import review_turns, reviews
from openrouter import ModelCall

# One call costs under a cent, so a review that asks no more once it has spent this stays under 5
ASKS_UNTIL_USD = Decimal("0.04")
SPENT = "The review reached its spending limit."

router = APIRouter(prefix="/agent/reviews/{review_id}", dependencies=[NEEDS_AGENT_KEY])


class ReviewWork(BaseModel):
    """Whose turn it is in a review, and what that specialist may know."""

    event_id: str
    title: str
    turn: int
    run: int
    specialist: Specialist
    is_agents_turn: bool
    known: dict[str, Any]


class Permission(BaseModel):
    """Whether a specialist may ask its model."""

    may_ask: bool


class TurnId(BaseModel):
    """A turn of a review, and the run it is taken in."""

    turn: int
    run: int


class SubmittedTurn(TurnId):
    """What a specialist says, and which try at its turn it is."""

    attempt: int
    work: TurnWork


class StoppedTurn(TurnId):
    """Why a specialist can't finish its turn."""

    reason: str


class SpecialistCall(ModelCall):
    """What a call to a model used, and the specialist that made it."""

    role: Specialist


def get_requested_review(review_id: str, database: Database) -> RowMapping:
    """Return a review as it stands once its event is held until the request is done."""
    query = select(reviews).where(reviews.c.id == review_id)
    found = database.execute(query).mappings().one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such review.")
    lock_event(database, found["event_id"])
    return database.execute(query).mappings().one()


RequestedReview = Annotated[RowMapping, Depends(get_requested_review, scope="function")]


@router.get("", operation_id="get_review_work")
def get_review_work(review: RequestedReview, database: Database) -> ReviewWork:
    """Return the turn to take, if any, and what its specialist may know."""
    is_running = review["status"] == ReviewStatus.RUNNING
    event = _event_of(database, review)
    said = turns_of(database, review["id"])
    known = specialist_input(database, event, said).model_dump(mode="json") if is_running else {}
    return ReviewWork(
        event_id=event.id,
        title=event.title,
        turn=len(said) + 1,
        run=review["run"],
        specialist=next_specialist(said),
        is_agents_turn=is_running,
        known=known,
    )


@router.post("/ask", operation_id="may_ask_model")
def may_ask_model(review: RequestedReview, database: Database) -> Permission:
    """Say whether a specialist may ask its model, which ends a review that may spend no more.

    Asked before every call and not when the work is read, so that an answer already paid for
    can still be submitted.
    """
    if _has_spent_all(database, review):
        move_review(database, review["id"], ReviewStatus.NO_SHARED_VIEW, SPENT)
        return Permission(may_ask=False)
    return Permission(may_ask=review["status"] == ReviewStatus.RUNNING)


@router.post("/turns", operation_id="submit_turn", status_code=status.HTTP_204_NO_CONTENT)
def submit_turn(submitted: SubmittedTurn, review: RequestedReview, database: Database) -> Response:
    """Take a specialist's turn, or refuse it with the rules it breaks. Once for each try."""
    if earlier := _earlier_result(database, review["id"], submitted):
        return answer_to_try(earlier["refusal"])
    said = turns_of(database, review["id"])
    if not _is_at(review, len(said) + 1, submitted):
        raise HTTPException(status.HTTP_409_CONFLICT, "The review isn't at this turn.")
    specialist = next_specialist(said)
    known = specialist_input(database, _event_of(database, review), said)
    refusal = " ".join(turn_refusals(database, known, specialist, submitted.work)) or None
    record = {
        "review_id": review["id"],
        "specialist": specialist,
        "refusal": refusal,
        "submitted_at": now(),
    }
    database.execute(insert(review_turns).values(record | submitted.model_dump(mode="json")))
    if submitted.work.conclusion and not refusal:
        move_review(database, review["id"], ReviewStatus.CONCLUDED)
    return answer_to_try(refusal)


@router.post("/stop", operation_id="stop_review", status_code=status.HTTP_204_NO_CONTENT)
def stop_review(stopped: StoppedTurn, review: RequestedReview, database: Database) -> None:
    """Stop a review until somebody has it try again, or end it if it can't. Once for each turn."""
    if not _is_at(review, len(turns_of(database, review["id"])) + 1, stopped):
        return
    if stopped.turn == MAX_TURNS:
        move_review(database, review["id"], ReviewStatus.NO_SHARED_VIEW, stopped.reason)
    elif _has_spent_all(database, review):
        move_review(database, review["id"], ReviewStatus.NO_SHARED_VIEW, SPENT)
    else:
        move_review(database, review["id"], ReviewStatus.STOPPED, stopped.reason)


@router.post(
    "/model-calls", operation_id="record_review_call", status_code=status.HTTP_204_NO_CONTENT
)
def record_review_call(call: SpecialistCall, review: RequestedReview, database: Database) -> None:
    """Record what a model call used, once."""
    record_call(database, call, Role(call.role), review["event_id"], review_id=review["id"])


def _event_of(connection: Connection, review: RowMapping) -> PlannedEvent:
    """Return the event whose award is reviewed."""
    event = find_event(connection, review["event_id"], PlannedEvent)
    assert event  # One with final offers has an RFQ
    return event


def _earlier_result(
    connection: Connection, review_id: str, tried: SubmittedTurn
) -> RowMapping | None:
    """Return what came of the same try before."""
    same = (
        review_turns.c.review_id == review_id,
        review_turns.c.turn == tried.turn,
        review_turns.c.run == tried.run,
        review_turns.c.attempt == tried.attempt,
    )
    return connection.execute(select(review_turns.c.refusal).where(*same)).mappings().one_or_none()


def _is_at(review: RowMapping, turn: int, asked: TurnId) -> bool:
    """Return whether a review is running, and at the turn asked about."""
    is_current = (asked.turn, asked.run) == (turn, review["run"])
    return review["status"] == ReviewStatus.RUNNING and is_current


def _has_spent_all(connection: Connection, review: RowMapping) -> bool:
    """Return whether a review may start no more calls."""
    return spent_on_review(connection, review["id"]) >= ASKS_UNTIL_USD
