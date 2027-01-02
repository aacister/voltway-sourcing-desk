"""The operations on one negotiation that only Voltway's agents may call."""

from typing import Annotated, NamedTuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from backend import moves
from backend.api_key import NEEDS_AGENT_KEY
from backend.cost_rates import find_cost_rates
from backend.delivery import deliver_all
from backend.dependencies import AppEngine, Database
from backend.event_lock import lock_event
from backend.model_calls import Role, record_call
from backend.negotiated_event import NegotiatedEvent, read_negotiated_event
from backend.negotiation_input import NegotiationInput, negotiation_input
from backend.real_events import may_trace
from backend.supplier_records import find_supplier
from backend.tables import threads
from backend.thread_records import Thread, read_thread
from openrouter import ModelCall

router = APIRouter(prefix="/agent/negotiations/{negotiation_id}", dependencies=[NEEDS_AGENT_KEY])


class NegotiationWork(NegotiationInput):
    """What the negotiator may know, and whether its work may be traced."""

    may_trace: bool


class NegotiationIds(NamedTuple):
    """The thread that a negotiation is on, its event, and whether its work may be traced."""

    thread_id: int
    event_id: str
    may_trace: bool


class Negotiation(NamedTuple):
    """The event and thread that a negotiator works on."""

    event: NegotiatedEvent
    thread: Thread


class Stop(BaseModel):
    """Why a negotiation can't carry on by itself."""

    round: int
    reason: str


def get_requested_ids(negotiation_id: str, database: Database) -> NegotiationIds:
    """Return the ids of the negotiation in the request's path, held until the request is done."""
    query = select(threads.c.id, threads.c.event_id, may_trace(threads.c.event_id))
    found = database.execute(query.where(threads.c.negotiation_id == negotiation_id)).one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such negotiation.")
    lock_event(database, found.event_id)
    return NegotiationIds(*found)


RequestedIds = Annotated[NegotiationIds, Depends(get_requested_ids, scope="function")]


def get_requested_negotiation(ids: RequestedIds, database: Database) -> Negotiation:
    """Return the negotiation in the request's path, as it stands once it is held."""
    event = read_negotiated_event(database, ids.event_id)
    return Negotiation(event, read_thread(database, ids.thread_id))


RequestedNegotiation = Annotated[Negotiation, Depends(get_requested_negotiation, scope="function")]


@router.get("", operation_id="get_negotiation")
def get_negotiation(
    ids: RequestedIds, negotiation: RequestedNegotiation, database: Database
) -> NegotiationWork:
    """Return what the negotiator may know."""
    event, thread = negotiation
    supplier = find_supplier(database, thread.supplier_id)
    assert supplier  # The thread's foreign key says so
    rates = find_cost_rates(database, supplier, event.rfq.product, event.clock.time.date())
    known = negotiation_input(event, thread, rates)
    return NegotiationWork(may_trace=ids.may_trace, **known.model_dump())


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
def record_model_call(call: ModelCall, ids: RequestedIds, database: Database) -> None:
    """Record what a model call used, once."""
    record_call(database, call, Role.NEGOTIATOR, ids.event_id, ids.thread_id)
