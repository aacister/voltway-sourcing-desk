"""The operations on a whole event that only Voltway's agents may call."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from backend.api_key import NEEDS_AGENT_KEY
from backend.dependencies import Database
from backend.drafts import Plan, take_plan
from backend.event_input import planner_input
from backend.event_lock import lock_event
from backend.event_records import Event, find_event
from backend.event_steps import AGENTS_STEPS, stop_work
from backend.model_calls import ModelCall, Role, record_call
from backend.statuses import EventStatus
from backend.submissions import Attempt, earlier_result, record_submission
from backend.tables import events

router = APIRouter(prefix="/agent/runs/{run_id}", dependencies=[NEEDS_AGENT_KEY])


class Work(BaseModel):
    """What the agents are to do on an event, and what the role that does it may know."""

    event_id: str
    title: str
    step: EventStatus
    turn: int
    is_agents_turn: bool
    known: dict[str, Any]


class SubmittedPlan(Attempt):
    """The planner's work."""

    plan: Plan


class Stop(BaseModel):
    """Why the agents can't finish a turn by themselves."""

    turn: int
    reason: str


class RoleCall(ModelCall):
    """What a call to a model used, and the role that made it."""

    role: Role


def get_requested_run(run_id: str, database: Database) -> Event:
    """Return the event that a run works on, held until the request is done."""
    query = select(events.c.id).where(events.c.run_id == run_id)
    event_id = database.execute(query).scalar_one_or_none()
    if event_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such run.")
    lock_event(database, event_id)
    event = find_event(database, event_id, Event)
    assert event  # It was found above
    return event


RequestedRun = Annotated[Event, Depends(get_requested_run, scope="function")]


@router.get("", operation_id="get_event_work")
def get_event_work(event: RequestedRun, database: Database) -> Work:
    """Return what the agents are to do now, if anything."""
    is_agents_turn = event.status in AGENTS_STEPS and event.stop_reason is None
    known = planner_input(database, event).model_dump(mode="json") if is_agents_turn else {}
    return Work(
        event_id=event.id,
        title=event.title,
        step=event.status,
        turn=event.turn,
        is_agents_turn=is_agents_turn,
        known=known,
    )


@router.post("/rfq", operation_id="submit_rfq", status_code=status.HTTP_204_NO_CONTENT)
def submit_rfq(submitted: SubmittedPlan, event: RequestedRun, database: Database) -> Response:
    """Take the planner's RFQ or question, or refuse it with the rules it breaks."""
    if earlier := earlier_result(database, event.id, submitted):
        return _answer(earlier.refusal)
    broken = take_plan(database, event, submitted.plan)
    refusal = record_submission(database, event.id, submitted, Role.PLANNER, submitted.plan, broken)
    return _answer(refusal)


@router.post("/stop", operation_id="stop_event_work", status_code=status.HTTP_204_NO_CONTENT)
def stop_event_work(stop: Stop, event: RequestedRun, database: Database) -> None:
    """Stop a turn until the category manager tries again, unless it is over."""
    stop_work(database, event.id, stop.turn, stop.reason)


@router.post(
    "/model-calls", operation_id="record_event_call", status_code=status.HTTP_204_NO_CONTENT
)
def record_event_call(call: RoleCall, event: RequestedRun, database: Database) -> None:
    """Record what a model call used, once."""
    used = ModelCall.model_validate(call.model_dump(include=set(ModelCall.model_fields)))
    record_call(database, used, call.role, event.id, None)


def _answer(refusal: str | None) -> Response:
    """Return the answer to a submission. Raising a refusal would undo the record of it."""
    if refusal:
        return JSONResponse({"detail": refusal}, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
