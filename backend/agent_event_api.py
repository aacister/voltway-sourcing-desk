"""The operations on a whole event that only Voltway's agents may call."""

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.api_key import NEEDS_AGENT_KEY
from backend.delivery import deliver_all
from backend.dependencies import AppEngine, Database, as_planned
from backend.drafts import Plan, take_plan
from backend.event_input import analyst_input, planner_input, scout_input
from backend.event_lock import lock_event
from backend.event_records import Event, find_event
from backend.event_steps import AGENTS_STEPS, stop_work
from backend.model_calls import Role, record_call
from backend.real_events import may_trace
from backend.recommendations import (
    Recommended,
    recommendation_refusals,
    record_recommendation,
)
from backend.shortlists import Shortlist, invite, shortlist_refusals
from backend.statuses import EventStatus
from backend.submissions import Attempt, earlier_result, record_submission
from backend.tables import events
from openrouter import ModelCall

router = APIRouter(prefix="/agent/runs/{run_id}", dependencies=[NEEDS_AGENT_KEY])


class Work(BaseModel):
    """What the agents are to do on an event, and what the role that does it may know."""

    event_id: str
    may_trace: bool
    title: str
    step: EventStatus
    turn: int
    is_agents_turn: bool
    known: dict[str, Any]


class SubmittedPlan(Attempt):
    """The planner's work."""

    plan: Plan


class SubmittedShortlist(Attempt):
    """The scout's work."""

    shortlist: Shortlist


class SubmittedRecommendation(Attempt):
    """The analyst's work."""

    recommendation: Recommended


class Stop(BaseModel):
    """Why the agents can't finish a turn by themselves."""

    turn: int
    reason: str


class RoleCall(ModelCall):
    """What a call to a model used, and the role that made it."""

    role: Role


def get_requested_event_id(run_id: str, database: Database) -> str:
    """Return the id of the event that a run works on, held until the request is done."""
    query = select(events.c.id).where(events.c.run_id == run_id)
    event_id = database.execute(query).scalar_one_or_none()
    if event_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such run.")
    lock_event(database, event_id)
    return event_id


RequestedEventId = Annotated[str, Depends(get_requested_event_id, scope="function")]


def get_requested_run(event_id: RequestedEventId, database: Database) -> Event:
    """Return the event that a run works on, as it stands once it is held."""
    event = find_event(database, event_id, Event)
    assert event  # It was found above
    return event


RequestedRun = Annotated[Event, Depends(get_requested_run, scope="function")]


@router.get("", operation_id="get_event_work")
def get_event_work(event: RequestedRun, database: Database) -> Work:
    """Return what the agents are to do now, if anything."""
    is_agents_turn = event.status in AGENTS_STEPS and event.stop_reason is None
    known = _known(database, event) if is_agents_turn else {}
    traceable = select(may_trace(events.c.id)).where(events.c.id == event.id)
    return Work(
        event_id=event.id,
        may_trace=database.execute(traceable).scalar_one(),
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


@router.post("/shortlist", operation_id="submit_shortlist", status_code=status.HTTP_204_NO_CONTENT)
def submit_shortlist(
    submitted: SubmittedShortlist,
    event: RequestedRun,
    database: Database,
    engine: AppEngine,
    after_commit: BackgroundTasks,
) -> Response:
    """Take the scout's shortlist and send the RFQ to it, or refuse it with the rules it breaks."""
    if earlier := earlier_result(database, event.id, submitted):
        return _answer(earlier.refusal)
    planned, shortlist = as_planned(event), submitted.shortlist
    broken = shortlist_refusals(database, planned, shortlist)
    refusal = record_submission(database, event.id, submitted, Role.SCOUT, shortlist, broken)
    if not refusal:
        after_commit.add_task(deliver_all, engine, invite(database, planned, shortlist))
    return _answer(refusal)


@router.post(
    "/recommendation",
    operation_id="submit_recommendation",
    status_code=status.HTTP_204_NO_CONTENT,
)
def submit_recommendation(
    submitted: SubmittedRecommendation, event: RequestedRun, database: Database
) -> Response:
    """Take the analyst's recommendation, or refuse it with the rules it breaks."""
    if earlier := earlier_result(database, event.id, submitted):
        return _answer(earlier.refusal)
    made = submitted.recommendation
    broken = recommendation_refusals(analyst_input(database, as_planned(event)), made)
    refusal = record_submission(database, event.id, submitted, Role.ANALYST, made, broken)
    if not refusal:
        record_recommendation(database, event.id, made)
    return _answer(refusal)


@router.post("/stop", operation_id="stop_event_work", status_code=status.HTTP_204_NO_CONTENT)
def stop_event_work(stop: Stop, event: RequestedRun, database: Database) -> None:
    """Stop a turn until the category manager tries again, unless it is over."""
    stop_work(database, event.id, stop.turn, stop.reason)


@router.post(
    "/model-calls", operation_id="record_event_call", status_code=status.HTTP_204_NO_CONTENT
)
def record_event_call(call: RoleCall, event_id: RequestedEventId, database: Database) -> None:
    """Record what a model call used, once."""
    used = ModelCall.model_validate(call.model_dump(include=set(ModelCall.model_fields)))
    record_call(database, used, call.role, event_id, None)


def _known(connection: Connection, event: Event) -> dict[str, Any]:
    """Return what the role at work on an event may know."""
    if event.status == EventStatus.PLANNING:
        return planner_input(connection, event).model_dump(mode="json")
    planned = as_planned(event)
    if event.status == EventStatus.SHORTLISTING:
        return scout_input(connection, planned).model_dump(mode="json")
    return analyst_input(connection, planned).model_dump(mode="json")


def _answer(refusal: str | None) -> Response:
    """Return the answer to a submission. Raising a refusal would undo the record of it."""
    if refusal:
        return JSONResponse({"detail": refusal}, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
