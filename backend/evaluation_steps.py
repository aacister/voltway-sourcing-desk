"""Moves the evaluation that is running on: starts its events, and ends it."""

from typing import NamedTuple

from sqlalchemy import Connection, Engine, or_, select, update

from backend import baseline
from backend.clock import now
from backend.comparisons import compare_when_over
from backend.delivery import deliver_all
from backend.evaluation_events import start_next
from backend.evaluation_records import spent_on
from backend.evaluation_scores import score_negotiations, score_recommendation
from backend.event_clock import settle_clock
from backend.event_lock import lock_event
from backend.event_steps import end_without_award
from backend.leaving_out import leave_out_where
from backend.statuses import Contestant, EvaluationStatus, EventStatus, ThreadStatus
from backend.tables import evaluation_events, evaluations, events, threads

NOBODY_TO_HELP = "It stopped, and nobody steps in during an evaluation."
OVER_THE_LIMIT = "The evaluation reached its spending limit."
STOPPED = "The evaluation was stopped."


class Step(NamedTuple):
    """What is left to do once a step is committed."""

    is_baselines_turn: bool = False
    message_ids: tuple[int, ...] = ()


def advance(engine: Engine) -> None:
    """Move the evaluation that is running on by a step, if there is one."""
    with engine.begin() as connection:
        step = _advance(connection)
    deliver_all(engine, list(step.message_ids))
    if step.is_baselines_turn:
        baseline.play(engine)


def stop(connection: Connection, evaluation_id: str, user_id: str) -> bool:
    """Stop an evaluation, keeping the scores of what is over. Return whether it was running."""
    is_running = evaluations.c.status == EvaluationStatus.RUNNING
    running = select(evaluations.c.id).where(evaluations.c.id == evaluation_id, is_running)
    if connection.execute(running.with_for_update()).one_or_none() is None:
        return False
    _cut_short(connection, evaluation_id, user_id, STOPPED)
    _end(connection, evaluation_id, EvaluationStatus.STOPPED)
    return True


def _advance(connection: Connection) -> Step:
    """Take a step, holding the evaluation so that only one caller does."""
    running = select(evaluations).where(evaluations.c.status == EvaluationStatus.RUNNING)
    evaluation = connection.execute(running.with_for_update()).mappings().one_or_none()
    if evaluation is None:
        return Step()
    evaluation_id = evaluation["id"]
    _do_without(connection, evaluation_id)
    _score_ended(connection, evaluation_id)
    if not _unended(connection, evaluation_id):
        _end(connection, evaluation_id, EvaluationStatus.FINISHED)
        return Step()
    if spent_on(connection, evaluation_id) >= evaluation["spending_limit_usd"]:
        _cut_short(connection, evaluation_id, evaluation["started_by"], OVER_THE_LIMIT)
        _end(connection, evaluation_id, EvaluationStatus.INCOMPLETE)
        return Step()
    message_ids = start_next(connection, evaluation_id)
    return Step(evaluation["contestant"] == Contestant.BASELINE, tuple(message_ids))


def _do_without(connection: Connection, evaluation_id: str) -> None:
    """Go on without each negotiation that has stopped, as nobody is there to help it."""
    stopped = threads.c.status == ThreadStatus.NEEDS_MANAGER
    query = (
        select(threads.c.event_id)
        .distinct()
        .join(evaluation_events, evaluation_events.c.event_id == threads.c.event_id)
    )
    found = query.where(evaluation_events.c.evaluation_id == evaluation_id, stopped)
    for event_id in connection.execute(found).scalars().all():
        time = settle_clock(connection, event_id)
        on_event = (threads.c.event_id == event_id) & stopped
        leave_out_where(connection, on_event, NOBODY_TO_HELP, None, time)
        compare_when_over(connection, event_id)


def _score_ended(connection: Connection, evaluation_id: str) -> None:
    """Score each event that has reached its recommendation, or stopped without one."""
    over = select(events.c.id).where(
        events.c.id.in_(_unended(connection, evaluation_id)),
        or_(events.c.status == EventStatus.WAITING_FOR_AWARD, events.c.is_stopped),
    )
    for event_id in connection.execute(over).scalars().all():
        score_negotiations(connection, event_id)
        score_recommendation(connection, event_id)
        ended = update(evaluation_events).where(evaluation_events.c.event_id == event_id)
        connection.execute(ended.values(ended_at=now()))


def _cut_short(connection: Connection, evaluation_id: str, user_id: str, reason: str) -> None:
    """End every event that is left, after scoring its negotiations that are over."""
    for event_id in _unended(connection, evaluation_id):
        lock_event(connection, event_id)  # So that none can end in between
    _score_ended(connection, evaluation_id)
    for event_id in _unended(connection, evaluation_id):
        score_negotiations(connection, event_id)
        end_without_award(connection, event_id, user_id, reason)


def _unended(connection: Connection, evaluation_id: str) -> list[str]:
    """Return an evaluation's events that aren't over."""
    query = select(evaluation_events.c.event_id).where(
        evaluation_events.c.evaluation_id == evaluation_id,
        evaluation_events.c.ended_at.is_(None),
    )
    return list(connection.execute(query).scalars())


def _end(connection: Connection, evaluation_id: str, status: EvaluationStatus) -> None:
    """Note how an evaluation ended."""
    ended = update(evaluations).where(evaluations.c.id == evaluation_id)
    connection.execute(ended.values(status=status, ended_at=now()))
