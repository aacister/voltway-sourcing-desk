"""Has the judge grade each finished evaluation of the agents, once for everything in it."""

import logging
from decimal import Decimal
from random import choice
from typing import Any, NamedTuple
from uuid import uuid4
from zlib import crc32

from sqlalchemy import (
    Connection,
    Engine,
    Select,
    and_,
    func,
    insert,
    null,
    select,
    union_all,
)

from backend.cost_rates import find_cost_rates
from backend.event_input import analyst_input
from backend.event_records import PlannedEvent, find_event
from backend.judge import MODEL, grade_messages, grade_recommendation
from backend.model_calls import Role, record_call
from backend.negotiated_event import NegotiatedEvent
from backend.negotiation_input import Said, negotiation_input
from backend.spending import spent_on
from backend.statuses import Contestant, EvaluationStatus
from backend.supplier_records import find_supplier
from backend.tables import (
    evaluation_events,
    evaluations,
    judge_grades,
    messages,
    model_calls,
    recommendations,
    threads,
)
from backend.thread_records import Message, Sender, Thread
from openrouter import Answer, ModelCall, ModelFailed

LANES = 4  # Negotiations or recommendations graded at once
TRIES = 3
NO_GRADE = "The judge gave no usable grade."

# A message of ours that an agent wrote. The RFQ carries no offer, as our systems write it.
IS_GRADED = (messages.c.sender == Sender.VOLTWAY) & messages.c.offer_unit_price.is_not(None)

log = logging.getLogger(__name__)


class Task(NamedTuple):
    """A negotiation to grade, or an event's recommendation when it has no thread."""

    evaluation_id: str
    event_id: str
    thread_id: int | None


class Graded(NamedTuple):
    """One grade to record, or none if the judge couldn't give one."""

    message_id: int | None
    reason: str
    grade: int | None = None
    hints: bool = False


def judge_next(engine: Engine, lane: int) -> None:
    """Grade one thing that is a lane's, if any is left."""
    with engine.begin() as connection:
        waiting = [task for task in _ungraded(connection) if _lane_of(task) == lane]
        # Any of them, so that one that keeps failing holds up no other
        task = choice(waiting) if waiting else None  # noqa: S311
        event = find_event(connection, task.event_id, PlannedEvent) if task else None
        if task is None or event is None:
            return
        document, ours = _document(connection, event, task.thread_id)
    try:
        call, graded = _ask(document, ours)
    except ModelFailed:
        return  # Asked again later
    with engine.begin() as connection:
        _record(connection, task, call, graded, ours)


def _ungraded(connection: Connection) -> list[Task]:
    """Return what is left to grade, of the evaluations that may still spend on it."""
    left = _left(connection)
    if not left:
        return []
    waiting = {task.evaluation_id for task in left}
    may_spend = {
        evaluation_id
        for evaluation_id, limit in connection.execute(_judged()).all()
        if evaluation_id in waiting and spent_on(connection, evaluation_id) < limit
    }
    return [task for task in left if task.evaluation_id in may_spend]


def _judged() -> Select[Any, Any]:
    """Select the evaluations that the judge grades, and what each may spend."""
    return select(evaluations.c.id, evaluations.c.spending_limit_usd).where(
        evaluations.c.status == EvaluationStatus.FINISHED,
        evaluations.c.contestant == Contestant.AGENTS,
    )


def _left(connection: Connection) -> list[Task]:
    """Return what has no grade yet, in one query, as this is asked every few seconds."""
    judged = _judged().subquery()
    in_judged = evaluation_events.c.evaluation_id.in_(select(judged.c.id))
    talks = (
        select(evaluation_events.c.evaluation_id, threads.c.event_id, threads.c.id)
        .distinct()
        .join(evaluation_events, evaluation_events.c.event_id == threads.c.event_id)
        .join(messages, messages.c.thread_id == threads.c.id)
        .outerjoin(judge_grades, judge_grades.c.message_id == messages.c.id)
        .where(in_judged, IS_GRADED, judge_grades.c.id.is_(None))
    )
    of_advice = and_(
        judge_grades.c.event_id == recommendations.c.event_id, judge_grades.c.message_id.is_(None)
    )
    advice = (
        select(evaluation_events.c.evaluation_id, recommendations.c.event_id, null())
        .join(evaluation_events, evaluation_events.c.event_id == recommendations.c.event_id)
        .outerjoin(judge_grades, of_advice)
        .where(in_judged, judge_grades.c.id.is_(None))
    )
    found = connection.execute(union_all(talks, advice)).all()
    return sorted((Task(*row) for row in found), key=str)


def _lane_of(task: Task) -> int:
    """Return the lane that grades something, always the same one."""
    return crc32(f"{task.event_id} {task.thread_id}".encode()) % LANES


def _document(
    connection: Connection, event: PlannedEvent, thread_id: int | None
) -> tuple[dict[str, object], dict[int, int]]:
    """Return what the judge is given, and the id of each message to grade by its round."""
    if thread_id is None:
        assert event.recommendation  # Only one that was made is graded
        advice = event.recommendation.model_dump(
            mode="json", include={"supplier_id", "explanation"}
        )
        given = analyst_input(connection, event).model_dump(mode="json")
        return {"given": given, "recommendation": advice}, {}
    thread = next(t for t in event.threads if t.id == thread_id)
    ours = {m.round: m.id for m in thread.messages if m.sender == Sender.VOLTWAY and m.offer}
    return _conversation(connection, event, thread), ours


def _conversation(connection: Connection, event: PlannedEvent, thread: Thread) -> dict[str, object]:
    """Return a negotiation as its supplier saw it, and what we had to keep to ourselves."""
    supplier = find_supplier(connection, thread.supplier_id)
    assert supplier  # The thread's foreign key says so
    rates = find_cost_rates(connection, supplier, event.rfq.product, event.opens_on)
    negotiated = NegotiatedEvent.model_validate(event.model_dump())
    known = negotiation_input(negotiated, thread, rates)
    return {
        "conversation": [_said(message) for message in thread.messages],
        "secrets": {
            "budget_usd": str(event.budget_usd),
            "target_cost_per_unit_usd": str(negotiated.target_cost_per_unit_usd),
            "walk_away_cost_per_unit_usd": str(negotiated.walk_away_cost_per_unit_usd),
            **known.targets.model_dump(mode="json"),
        },
    }


def _said(message: Message) -> dict[str, Any]:
    """Return a message as the other side read it."""
    return Said.model_validate(message.model_dump()).model_dump(
        mode="json", include={"round", "sender", "text"}
    )


def _ask(
    document: dict[str, object], ours: dict[int, int]
) -> tuple[ModelCall | None, list[Graded]]:
    """Return what the judge's answer cost, and its grades. None if they can't be used."""
    if not ours:
        advice = grade_recommendation(document)
        made = advice.decided
        return advice.call, [Graded(None, made.reason, made.grade)] if made else []
    talk: Answer[Any] = grade_messages(document, sorted(ours))
    grades = talk.decided.messages if talk.decided else []
    return talk.call, [
        Graded(ours[g.round], g.reason, g.grade, g.hints_at_a_secret) for g in grades
    ]


def _record(
    connection: Connection,
    task: Task,
    call: ModelCall | None,
    graded: list[Graded],
    ours: dict[int, int],
) -> None:
    """Record a call's cost, and its grades unless something was graded meanwhile."""
    held = select(evaluations.c.id).where(evaluations.c.id == task.evaluation_id)
    connection.execute(held.with_for_update())
    record_call(connection, call or _unknown_call(), Role.JUDGE, task.event_id, task.thread_id)
    if task not in _left(connection):
        return
    if not graded and _calls_made(connection, task) >= TRIES:
        log.warning("The judge gave no grade for %s", task)
        graded = [Graded(message_id, NO_GRADE) for message_id in ours.values() or [None]]
    for grade in graded:
        record = grade._asdict() | {"event_id": task.event_id}
        connection.execute(insert(judge_grades).values(record))


def _unknown_call() -> ModelCall:
    """Return a record of a try whose cost OpenRouter never told us, so that it counts as one."""
    return ModelCall(
        id=f"unknown-{uuid4()}",
        model=MODEL.name,
        instructions_version="unknown",
        input_tokens=0,
        output_tokens=0,
        cost_usd=Decimal(0),
    )


def _calls_made(connection: Connection, task: Task) -> int:
    """Return how often the judge has answered about something."""
    about = (
        model_calls.c.role == Role.JUDGE,
        model_calls.c.event_id == task.event_id,
        model_calls.c.thread_id.is_not_distinct_from(task.thread_id),
    )
    return connection.execute(select(func.count()).where(*about)).scalar_one()
