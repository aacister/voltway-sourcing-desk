"""The operations on one negotiation that only Voltway's agents may call."""

from typing import Annotated, NamedTuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from backend import moves
from backend.api_key import NEEDS_AGENT_KEY
from backend.delivery import deliver_all
from backend.dependencies import AppEngine, Database
from backend.event_lock import lock_event
from backend.event_records import ApprovedEvent, find_event
from backend.market_rates import find_transit_days
from backend.model_calls import ModelCall, Role, record_call
from backend.negotiation_input import NegotiationInput, negotiation_input
from backend.tables import threads
from backend.thread_records import Thread

router = APIRouter(prefix="/agent/negotiations/{negotiation_id}", dependencies=[NEEDS_AGENT_KEY])


class Negotiation(NamedTuple):
    """The event and thread that a negotiator works on."""

    event: ApprovedEvent
    thread: Thread


class Stop(BaseModel):
    """Why a negotiation can't carry on by itself."""

    round: int
    reason: str


def get_requested_negotiation(negotiation_id: str, database: Database) -> Negotiation:
    """Return the negotiation in the request's path, held until the request is done."""
    query = select(threads.c.id, threads.c.event_id)
    found = database.execute(query.where(threads.c.negotiation_id == negotiation_id)).one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such negotiation.")
    lock_event(database, found.event_id)
    event = find_event(database, found.event_id, ApprovedEvent)
    assert event  # The thread's foreign key says so
    return Negotiation(event, next(t for t in event.threads if t.id == found.id))


RequestedNegotiation = Annotated[Negotiation, Depends(get_requested_negotiation, scope="function")]


@router.get("", operation_id="get_negotiation")
def get_negotiation(negotiation: RequestedNegotiation, database: Database) -> NegotiationInput:
    """Return what the negotiator may know."""
    event, thread = negotiation
    transit_days = find_transit_days(database, thread.supplier_id, event.clock.time.date())
    return negotiation_input(event, thread, transit_days)


@router.post(
    "/moves",
    operation_id="make_move",
    status_code=status.HTTP_204_NO_CONTENT,
)
def make_move(
    move: moves.Move,
    negotiation: RequestedNegotiation,
    database: Database,
    engine: AppEngine,
    after_commit: BackgroundTasks,
) -> Response:
    """Make the negotiator's next move, or refuse it with the rules it breaks."""
    outcome = moves.make_move(database, *negotiation, move)
    if outcome.refusal:
        # Returned rather than raised, which would undo the record of the refusal
        body = {"detail": outcome.refusal, "is_stopped": outcome.is_stopped}
        return JSONResponse(body, status.HTTP_422_UNPROCESSABLE_CONTENT)
    if outcome.message_id:
        after_commit.add_task(deliver_all, engine, [outcome.message_id])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/stop", operation_id="record_stop", status_code=status.HTTP_204_NO_CONTENT)
def record_stop(stop: Stop, negotiation: RequestedNegotiation, database: Database) -> None:
    """Stop a negotiation until the category manager lets it carry on, unless it has moved on."""
    if stop.round == negotiation.thread.messages[-1].round:
        moves.stop(database, *negotiation, stop.reason)


@router.post(
    "/model-calls", operation_id="record_model_call", status_code=status.HTTP_204_NO_CONTENT
)
def record_model_call(
    call: ModelCall, negotiation: RequestedNegotiation, database: Database
) -> None:
    """Record what a model call used, once."""
    thread = negotiation.thread
    record_call(database, call, Role.NEGOTIATOR, negotiation.event.id, thread.id)
