"""Starting an evaluation of the agents or the baseline, following it, and reading its results."""

from decimal import Decimal
from typing import Annotated, Self
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from backend.advice_awards import copy_awards
from backend.advice_scores import AdviceComparison, compare_ways
from backend.clock import now
from backend.dependencies import NEEDS_SIGN_IN, Database, SignedIn
from backend.evaluation_events import copy_events
from backend.evaluation_records import (
    Evaluation,
    EvaluationSummary,
    all_evaluations,
    find_evaluation,
)
from backend.evaluation_steps import stop
from backend.grading import awaiting_a_person
from backend.judge_records import MessageGrade, grades_in
from backend.negotiation_records import NegotiationRecord, negotiations_of
from backend.statuses import Contestant, EvaluationStatus, TestSet
from backend.tables import evaluation_events, evaluations, threads
from backend.thread_records import Thread, read_thread
from supplier_sim.limits import suppliers_version

router = APIRouter(prefix="/evaluations", dependencies=[NEEDS_SIGN_IN])


class NewEvaluation(BaseModel):
    """What to evaluate, and the most it may spend on models."""

    set: TestSet
    contestant: Contestant
    spending_limit_usd: Annotated[Decimal, Field(gt=0, le=10, decimal_places=2)] = Decimal(1)
    tries: Annotated[int, Field(ge=1, le=8)] = 8  # At each fixed award

    @model_validator(mode="after")
    def _only_agents_advise(self) -> Self:
        """Refuse the baseline for the fixed awards, which nobody negotiates."""
        if self.set == TestSet.AWARDS and self.contestant == Contestant.BASELINE:
            raise ValueError("The baseline can't advise on an award.")
        return self


class Started(BaseModel):
    """The evaluation that was started."""

    id: str


class Conversation(BaseModel):
    """One of an evaluation's negotiations in full."""

    thread: Thread
    negotiation: NegotiationRecord
    judged: list[MessageGrade]
    awaiting_you: list[int]  # Messages to grade before the judge's grade is shown


@router.post("", operation_id="start_evaluation", status_code=status.HTTP_201_CREATED)
def start_evaluation(new: NewEvaluation, user: SignedIn, database: Database) -> Started:
    """Start an evaluation, unless one is running. The heartbeat carries it on from here."""
    evaluation_id = f"eval-{uuid4().hex[:8]}"
    record = {
        "id": evaluation_id,
        "suppliers_version": suppliers_version(),
        "status": EvaluationStatus.RUNNING,
        "started_by": user.id,
        "started_at": now(),
    }
    try:
        database.execute(insert(evaluations).values(new.model_dump(exclude={"tries"}) | record))
    except IntegrityError as error:  # The index allows only one that is running
        reason = "An evaluation is already running."
        raise HTTPException(status.HTTP_409_CONFLICT, reason) from error
    if new.set == TestSet.AWARDS:
        copy_awards(database, evaluation_id, new.tries)
    else:
        copy_events(database, evaluation_id, new.set)
    return Started(id=evaluation_id)


@router.get("", operation_id="list_evaluations")
def list_evaluations(database: Database) -> list[EvaluationSummary]:
    """Return every evaluation, newest first."""
    return all_evaluations(database)


@router.get("/{evaluation_id}", operation_id="get_evaluation")
def get_evaluation(evaluation_id: str, database: Database) -> Evaluation:
    """Return an evaluation in full."""
    evaluation = find_evaluation(database, evaluation_id)
    if evaluation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such evaluation.")
    return evaluation


@router.get("/{evaluation_id}/advice", operation_id="get_advice_comparison")
def get_advice_comparison(evaluation_id: str, database: Database) -> AdviceComparison:
    """Return how the ways of advising on the fixed awards compare, once they are all tried."""
    query = select(evaluations.c.ended_at).where(
        evaluations.c.id == evaluation_id, evaluations.c.set == TestSet.AWARDS
    )
    evaluation = database.execute(query).one_or_none()
    if evaluation is None:
        reason = "There is no such comparison of ways of advising."
        raise HTTPException(status.HTTP_404_NOT_FOUND, reason)
    if evaluation.ended_at is None:
        reason = "The ways can be compared once the evaluation has ended."
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    return compare_ways(database, evaluation_id)


@router.post(
    "/{evaluation_id}/stop", operation_id="stop_evaluation", status_code=status.HTTP_204_NO_CONTENT
)
def stop_evaluation(evaluation_id: str, user: SignedIn, database: Database) -> None:
    """Stop an evaluation that is running. What is over by then keeps its scores."""
    if not stop(database, evaluation_id, user.id):
        get_evaluation(evaluation_id, database)  # Says so if there is none
        raise HTTPException(status.HTTP_409_CONFLICT, "This evaluation has already ended.")


@router.get("/{evaluation_id}/negotiations/{thread_id}", operation_id="get_conversation")
def get_conversation(evaluation_id: str, thread_id: int, database: Database) -> Conversation:
    """Return the messages of a negotiation that is over. Nobody may read the held-out set's."""
    query = (
        select(evaluation_events.c.event_id, evaluations.c.set, evaluations.c.ended_at)
        .join(evaluations)
        .join(threads, threads.c.event_id == evaluation_events.c.event_id)
        .where(evaluations.c.id == evaluation_id, threads.c.id == thread_id)
    )
    found = database.execute(query).one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such negotiation.")
    if found.set == TestSet.HELD_OUT:
        reason = "The held-out set is only for scoring, so its messages are never shown."
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    if found.ended_at is None:
        reason = "The messages can be read once the evaluation has ended."
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    records = negotiations_of(database, found.event_id)
    thread = read_thread(database, thread_id)
    hidden = awaiting_a_person(database, evaluation_id)
    judged = [
        grade
        for event in grades_in(database, [evaluation_id])[evaluation_id]
        for grade in event.by_thread.get(thread_id, [])
    ]
    return Conversation(
        thread=thread,
        judged=[grade for grade in judged if grade.message_id not in hidden],
        awaiting_you=sorted(hidden & {grade.message_id for grade in judged}),
        negotiation=next(record for record in records if record.thread_id == thread_id),
    )
