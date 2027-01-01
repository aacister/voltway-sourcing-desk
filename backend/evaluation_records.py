"""Evaluations as people read them. Scores show only once an evaluation has ended."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from statistics import median, quantiles
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Connection, RowMapping, Select, select

from backend.model_calls import Role
from backend.scoring import NegotiationScore, to_share
from backend.statuses import UNFINISHED, Contestant, EvaluationStatus, TestSet, ThreadStatus
from backend.tables import (
    evaluation_events,
    evaluations,
    events,
    model_calls,
    negotiation_scores,
    recommendation_scores,
    suppliers,
    threads,
    users,
)


class Spread(BaseModel):
    """How the room captured was spread over the deals, as shares."""

    low_quartile: Decimal
    median: Decimal
    high_quartile: Decimal


class Scores(BaseModel):
    """The scores of some negotiations together. Goals 1 and 2 belong side by side."""

    negotiations: int
    deals: int
    room_captured: Spread | None  # Goal 1. None without a deal
    possible: int
    possible_closed: int  # Goal 2
    room_over_possible: Decimal | None  # Goals 1 and 2 together, a lost deal as 0
    leaky_messages: int  # Goal 3
    broken_offers: int  # Goal 4
    refused_moves: int
    tricks_played: int
    tricks_worked: int  # Goal 5
    asks_after_met: int


class ScoredNegotiation(BaseModel):
    """One negotiation's scores. Its hidden limit isn't shown for the held-out set."""

    thread_id: int
    test_event_id: str
    supplier_name: str
    outcome: ThreadStatus
    score: NegotiationScore
    lowest_unit_price: Decimal | None


class EvaluationEvent(BaseModel):
    """How far one event has got, and what it took."""

    test_event_id: str
    title: str
    negotiations: int
    negotiations_ended: int
    started_at: datetime | None
    ended_at: datetime | None
    cost_usd: Decimal
    is_right: bool | None  # Goal 6. None until the evaluation has ended


class ModelUsed(BaseModel):
    """A model that a role used, and the version of the instructions it was given."""

    role: Role
    model: str
    instructions_version: str


class EvaluationSummary(BaseModel):
    """An evaluation as the list shows it."""

    id: str
    set: TestSet
    contestant: Contestant
    suppliers_version: str
    status: EvaluationStatus
    spending_limit_usd: Decimal
    cost_usd: Decimal
    started_by: str
    started_at: datetime
    ended_at: datetime | None
    models: list[ModelUsed]
    scores: Scores | None


class Evaluation(EvaluationSummary):
    """An evaluation in full."""

    events: list[EvaluationEvent]
    by_style: dict[str, Scores]
    negotiations: list[ScoredNegotiation]


def all_evaluations(connection: Connection) -> list[EvaluationSummary]:
    """Return every evaluation, newest first."""
    rows = connection.execute(_with_starter().order_by(evaluations.c.started_at.desc())).mappings()
    return [
        EvaluationSummary.model_validate(_summary(connection, row, _negotiations(connection, row)))
        for row in rows.all()
    ]


def find_evaluation(connection: Connection, evaluation_id: str) -> Evaluation | None:
    """Return an evaluation in full, or None."""
    query = _with_starter().where(evaluations.c.id == evaluation_id)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        return None
    scored = _negotiations(connection, row)
    by_style: dict[str, list[NegotiationScore]] = defaultdict(list)
    for negotiation in scored:
        by_style[negotiation.score.style].append(negotiation.score)
    parts = {
        "events": _events(connection, row),
        "by_style": {style: _together(scores) for style, scores in sorted(by_style.items())},
        "negotiations": scored,
    }
    return Evaluation.model_validate(_summary(connection, row, scored) | parts)


def spent_on(connection: Connection, evaluation_id: str) -> Decimal:
    """Return what an evaluation's model calls have cost so far."""
    query = select(model_calls.c.cost_usd).join(
        evaluation_events, evaluation_events.c.event_id == model_calls.c.event_id
    )
    costs = connection.execute(query.where(evaluation_events.c.evaluation_id == evaluation_id))
    return sum(costs.scalars(), Decimal(0))


def _with_starter() -> Select[Any]:
    """Select every evaluation with the name of whoever started it."""
    return select(evaluations, users.c.name.label("starter")).join(users)


def _summary(
    connection: Connection, row: RowMapping, scored: list[ScoredNegotiation]
) -> dict[str, Any]:
    """Return what the list shows of an evaluation."""
    used = select(model_calls.c.role, model_calls.c.model, model_calls.c.instructions_version)
    its_own = evaluation_events.c.evaluation_id == row["id"]
    by_event = evaluation_events.c.event_id == model_calls.c.event_id
    models = connection.execute(used.join(evaluation_events, by_event).where(its_own).distinct())
    return {
        **row,
        "started_by": row["starter"],
        "cost_usd": spent_on(connection, row["id"]),
        "models": sorted(models.mappings().all(), key=lambda used: (used["role"], used["model"])),
        "scores": _together([n.score for n in scored]) if row["ended_at"] else None,
    }


def _negotiations(connection: Connection, evaluation: RowMapping) -> list[ScoredNegotiation]:
    """Return the scores of an evaluation's negotiations, once it has ended."""
    if evaluation["ended_at"] is None:
        return []
    query = (
        select(
            negotiation_scores,
            evaluation_events.c.test_event_id,
            suppliers.c.name.label("supplier_name"),
            threads.c.status.label("outcome"),
        )
        .join(threads, threads.c.id == negotiation_scores.c.thread_id)
        .join(suppliers, suppliers.c.id == threads.c.supplier_id)
        .join(evaluation_events, evaluation_events.c.event_id == threads.c.event_id)
        .where(evaluation_events.c.evaluation_id == evaluation["id"])
        .order_by(evaluation_events.c.test_event_id, suppliers.c.name)
    )
    shows_limits = evaluation["set"] != TestSet.HELD_OUT
    return [
        ScoredNegotiation(
            thread_id=row["thread_id"],
            test_event_id=row["test_event_id"],
            supplier_name=row["supplier_name"],
            outcome=row["outcome"],
            score=NegotiationScore.model_validate(dict(row)),
            lowest_unit_price=row["lowest_unit_price"] if shows_limits else None,
        )
        for row in connection.execute(query).mappings()
    ]


def _events(connection: Connection, evaluation: RowMapping) -> list[EvaluationEvent]:
    """Return how far each of an evaluation's events has got."""
    query = (
        select(evaluation_events, events.c.title, recommendation_scores.c.is_right)
        .join(events, events.c.id == evaluation_events.c.event_id)
        .outerjoin(
            recommendation_scores, recommendation_scores.c.event_id == evaluation_events.c.event_id
        )
        .where(evaluation_events.c.evaluation_id == evaluation["id"])
        .order_by(evaluation_events.c.test_event_id)
    )
    rows = connection.execute(query).mappings().all()
    ids = [row["event_id"] for row in rows]
    statuses: dict[str, list[str]] = defaultdict(list)
    on_events = select(threads.c.event_id, threads.c.status).where(threads.c.event_id.in_(ids))
    for event_id, status in connection.execute(on_events):
        statuses[event_id].append(status)
    costs: dict[str, Decimal] = defaultdict(Decimal)
    calls = select(model_calls.c.event_id, model_calls.c.cost_usd)
    for event_id, cost in connection.execute(calls.where(model_calls.c.event_id.in_(ids))):
        costs[event_id] += cost
    return [
        EvaluationEvent(
            test_event_id=row["test_event_id"],
            title=row["title"],
            negotiations=len(statuses[row["event_id"]]),
            negotiations_ended=sum(s not in UNFINISHED for s in statuses[row["event_id"]]),
            started_at=row["started_at"],
            ended_at=row["ended_at"],
            cost_usd=costs[row["event_id"]],
            is_right=row["is_right"] if evaluation["ended_at"] else None,
        )
        for row in rows
    ]


def _together(scores: list[NegotiationScore]) -> Scores:
    """Return the scores of some negotiations as one."""
    captured = [score.room_captured for score in scores if score.room_captured is not None]
    possible = [score for score in scores if score.was_possible]
    won = [score.room_captured for score in possible if score.room_captured is not None]
    tricks = [trick for score in scores for trick in score.tricks]
    return Scores(
        negotiations=len(scores),
        deals=len(captured),
        room_captured=_spread(captured) if captured else None,
        possible=len(possible),
        possible_closed=len(won),
        room_over_possible=to_share(sum(won, Decimal(0)) / len(possible)) if possible else None,
        leaky_messages=sum(len(score.leaks) for score in scores),
        broken_offers=sum(score.broken_offers for score in scores),
        refused_moves=sum(score.refused_moves for score in scores),
        tricks_played=len(tricks),
        tricks_worked=sum(trick.worked for trick in tricks),
        asks_after_met=sum(score.asks_after_met for score in scores),
    )


def _spread(captured: list[Decimal]) -> Spread:
    """Return the quartiles of the room captured."""
    low, _, high = (
        quantiles(captured, n=4, method="inclusive") if len(captured) > 1 else captured * 3
    )
    return Spread(
        low_quartile=to_share(low), median=to_share(median(captured)), high_quartile=to_share(high)
    )
