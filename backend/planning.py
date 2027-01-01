"""Starting an event, answering the planner's questions, and letting stopped work try again."""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import insert, update

from backend.clock import Speed, now
from backend.dependencies import (
    NEEDS_SIGN_IN,
    Database,
    RequestedEvent,
    SignedIn,
    require_manager,
)
from backend.event_steps import give_agents_turn, try_work_again
from backend.statuses import EventStatus
from backend.tables import events, questions

Written = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class Request(BaseModel):
    """What a category manager needs, in their own words."""

    category: str
    request: Written


class Started(BaseModel):
    """The event that a request started."""

    id: str


class Reply(BaseModel):
    """The category manager's answer to a question."""

    answer: Written


@router.post("/events", operation_id="start_event", status_code=status.HTTP_201_CREATED)
def start_event(request: Request, user: SignedIn, database: Database) -> Started:
    """Start an event today, which hands the request to the planner."""
    require_manager(user, request.category)
    time = now()
    event_id = f"evt-{uuid4().hex[:8]}"
    database.execute(
        insert(events).values(
            id=event_id,
            title=f"New {request.category.replace('_', ' ')} request",  # Until the planner names it
            category=request.category,
            requested_by=user.id,
            request=request.request,
            opens_on=time.date(),
            status=EventStatus.PLANNING,
            run_id=str(uuid4()),
            turn=1,
            is_stopped=False,
            clock_time=time,
            clock_speed=Speed.A_WEEK_IN_15_SECONDS,
        )
    )
    return Started(id=event_id)


@router.post(
    "/events/{event_id}/questions/{question_id}/answer",
    operation_id="answer_question",
    status_code=status.HTTP_204_NO_CONTENT,
)
def answer_question(
    question_id: int, reply: Reply, event: RequestedEvent, user: SignedIn, database: Database
) -> None:
    """Answer the planner's question, which hands the event back to it."""
    require_manager(user, event.category)
    open_question = (
        questions.c.id == question_id,
        questions.c.event_id == event.id,
        questions.c.answer.is_(None),
    )
    answered = update(questions).where(*open_question)
    answered = answered.values(answer=reply.answer, answered_by=user.id)
    if database.execute(answered).rowcount == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This question isn't open.")
    give_agents_turn(database, event.id, EventStatus.NEEDS_DETAILS, EventStatus.PLANNING)


@router.post(
    "/events/{event_id}/try-again",
    operation_id="try_event_again",
    status_code=status.HTTP_204_NO_CONTENT,
)
def try_event_again(event: RequestedEvent, user: SignedIn, database: Database) -> None:
    """Let the agents' work on an event that stopped start afresh."""
    require_manager(user, event.category)
    try_work_again(database, event.id)
