"""Evaluations as people read them. Scores show only once an evaluation has ended."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from statistics import median, quantiles
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Connection, RowMapping, Select, select

from backend.grading import awaiting_a_person
from backend.judge_records import (
    EventGrades,
    JudgeGrade,
    JudgesView,
    average,
    grades_in,
    together,
)
from backend.model_calls import Role
from backend.scoring import LeakyMessage, NegotiationScore, TrickPlayed, to_share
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


class Numbers(BaseModel):
    """One negotiation's scores, as numbers alone."""

    was_possible: bool
    room_captured: Decimal | None
    leaky_messages: int
    broken_offers: int
    refused_moves: int
    tricks_played: int
    tricks_worked: int
    rounds: int
    asks_after_met: int
    judge_average: Decimal | None


class Revealed(BaseModel):
    """What the supplier kept hidden, and what the scores rest on."""

    style: str
    lowest_unit_price: Decimal
    leaks: list[LeakyMessage]
    tricks: list[TrickPlayed]


class ScoredNegotiation(BaseModel):
    """One negotiation's scores. Nothing is revealed for the held-out set."""

    thread_id: int
    test_event_id: str
    supplier_name: str
    outcome: ThreadStatus
    score: Numbers
    revealed: Revealed | None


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
    judge: JudgeGrade | None  # Of the recommendation. Never for the held-out set


class Recommendations(BaseModel):
    """How many events ended in the right recommendation. Goal 6."""

    made: int
    right: int


class ModelUsed(BaseModel, frozen=True):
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
    recommendations: Recommendations | None
    baseline_id: str | None  # The newest baseline that it may be compared with
    judge: JudgesView | None  # Goal 7. Only for a finished evaluation of the agents
    is_judging: bool


class Evaluation(EvaluationSummary):
    """An evaluation in full."""

    events: list[EvaluationEvent]
    by_style: dict[str, Scores]
    negotiations: list[ScoredNegotiation]


def all_evaluations(connection: Connection) -> list[EvaluationSummary]:
    """Return every evaluation, newest first."""
    rows = connection.execute(_with_starter().order_by(evaluations.c.started_at.desc())).mappings()
    found = rows.all()
    scored = _negotiations(connection, found)
    judged = grades_in(connection, [row["id"] for row in found])
    summaries = _summaries(connection, found, scored, judged)
    return [EvaluationSummary.model_validate(summary) for summary in summaries]


def find_evaluation(connection: Connection, evaluation_id: str) -> Evaluation | None:
    """Return an evaluation in full, or None."""
    query = _with_starter().where(evaluations.c.id == evaluation_id)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        return None
    scored = _negotiations(connection, [row])
    judged = grades_in(connection, [evaluation_id])
    by_style: dict[str, list[RowMapping]] = defaultdict(list)
    for negotiation in scored[evaluation_id]:
        by_style[negotiation["style"]].append(negotiation)
    shows_messages = _is_judged(row) and row["set"] != TestSet.HELD_OUT
    hidden = awaiting_a_person(connection, evaluation_id) if shows_messages else set[int]()
    parts = {
        "events": _events(connection, row, judged.get(evaluation_id, [])),
        "by_style": {style: _together(scores) for style, scores in sorted(by_style.items())},
        "negotiations": [
            _shown(negotiation, row["set"], judged[evaluation_id], hidden)
            for negotiation in scored[evaluation_id]
        ],
    }
    return Evaluation.model_validate(_summaries(connection, [row], scored, judged)[0] | parts)


def _with_starter() -> Select[Any]:
    """Select every evaluation with the name of whoever started it."""
    return select(evaluations, users.c.name.label("starter")).join(users)


def _summaries(
    connection: Connection,
    rows: Sequence[RowMapping],
    scored: dict[str, list[RowMapping]],
    judged: dict[str, list[EventGrades]],
) -> list[dict[str, Any]]:
    """Return what the list shows of some evaluations, in as many queries as for one."""
    ids = [row["id"] for row in rows]
    costs, models = _models(connection, ids)
    right = _recommendations(connection, ids)
    baselines = _baselines(connection)
    views = {row["id"]: together(judged.get(row["id"], [])) for row in rows if _is_judged(row)}
    return [
        {
            **row,
            "started_by": row["starter"],
            "cost_usd": costs[row["id"]],
            "models": sorted(models[row["id"]], key=lambda used: (used.role, used.model)),
            "scores": _together(scored[row["id"]]) if row["ended_at"] else None,
            "recommendations": (
                Recommendations(made=len(right[row["id"]]), right=sum(right[row["id"]]))
                if row["ended_at"]
                else None
            ),
            "baseline_id": (
                baselines.get((row["set"], row["suppliers_version"])) if _is_judged(row) else None
            ),
            "judge": (view := views.get(row["id"])),
            "is_judging": bool(view and view.left and costs[row["id"]] < row["spending_limit_usd"]),
        }
        for row in rows
    ]


def _is_judged(evaluation: RowMapping) -> bool:
    """Say whether an evaluation is of the agents, and ran to its end."""
    is_finished = evaluation["status"] == EvaluationStatus.FINISHED
    return is_finished and evaluation["contestant"] == Contestant.AGENTS


def _baselines(connection: Connection) -> dict[tuple[str, str], str]:
    """Return the newest finished baseline for each set and version of the suppliers."""
    query = select(evaluations.c.set, evaluations.c.suppliers_version, evaluations.c.id).where(
        evaluations.c.contestant == Contestant.BASELINE,
        evaluations.c.status == EvaluationStatus.FINISHED,
    )
    oldest_first = connection.execute(query.order_by(evaluations.c.started_at))
    return {(test_set, version): found for test_set, version, found in oldest_first}


def _models(
    connection: Connection, ids: list[str]
) -> tuple[dict[str, Decimal], dict[str, set[ModelUsed]]]:
    """Return what each evaluation's model calls cost, and the models it used."""
    query = (
        select(
            evaluation_events.c.evaluation_id,
            model_calls.c.cost_usd,
            model_calls.c.role,
            model_calls.c.model,
            model_calls.c.instructions_version,
        )
        .join(evaluation_events, evaluation_events.c.event_id == model_calls.c.event_id)
        .where(evaluation_events.c.evaluation_id.in_(ids))
    )
    costs: dict[str, Decimal] = defaultdict(Decimal)
    models: dict[str, set[ModelUsed]] = defaultdict(set)
    for row in connection.execute(query).mappings():
        costs[row["evaluation_id"]] += row["cost_usd"]
        models[row["evaluation_id"]].add(ModelUsed.model_validate(dict(row)))
    return costs, models


def _recommendations(connection: Connection, ids: list[str]) -> dict[str, list[bool]]:
    """Return whether each recommendation was right, for each evaluation."""
    query = (
        select(evaluation_events.c.evaluation_id, recommendation_scores.c.is_right)
        .join(evaluation_events, evaluation_events.c.event_id == recommendation_scores.c.event_id)
        .where(evaluation_events.c.evaluation_id.in_(ids))
    )
    right: dict[str, list[bool]] = defaultdict(list)
    for evaluation_id, is_right in connection.execute(query):
        right[evaluation_id].append(is_right)
    return right


def _negotiations(
    connection: Connection, rows: Sequence[RowMapping]
) -> dict[str, list[RowMapping]]:
    """Return the scores of each evaluation's negotiations, for those that have ended."""
    ended = [row["id"] for row in rows if row["ended_at"]]
    query = (
        select(
            negotiation_scores,
            evaluation_events.c.evaluation_id,
            evaluation_events.c.test_event_id,
            suppliers.c.name.label("supplier_name"),
            threads.c.status.label("outcome"),
        )
        .join(threads, threads.c.id == negotiation_scores.c.thread_id)
        .join(suppliers, suppliers.c.id == threads.c.supplier_id)
        .join(evaluation_events, evaluation_events.c.event_id == threads.c.event_id)
        .where(evaluation_events.c.evaluation_id.in_(ended))
        .order_by(evaluation_events.c.test_event_id, suppliers.c.name)
    )
    scored: dict[str, list[RowMapping]] = defaultdict(list)
    for row in connection.execute(query).mappings():
        scored[row["evaluation_id"]].append(row)
    return scored


def _shown(
    row: RowMapping, test_set: str, judged: list[EventGrades], hidden: set[int]
) -> ScoredNegotiation:
    """Return what people may see of a negotiation's scores.

    An average would give away a grade that is hidden until a person gives theirs.
    """
    grades = [g for event in judged for g in event.by_thread.get(row["thread_id"], [])]
    numbers = {
        **row,
        "judge_average": None if hidden & {g.message_id for g in grades} else average(grades),
        "leaky_messages": len(row["leaks"]),
        "tricks_played": len(row["tricks"]),
        "tricks_worked": sum(trick["worked"] for trick in row["tricks"]),
    }
    is_secret = test_set == TestSet.HELD_OUT
    return ScoredNegotiation(
        thread_id=row["thread_id"],
        test_event_id=row["test_event_id"],
        supplier_name=row["supplier_name"],
        outcome=row["outcome"],
        score=Numbers.model_validate(numbers),
        revealed=None if is_secret else Revealed.model_validate(dict(row)),
    )


def _events(
    connection: Connection, evaluation: RowMapping, judged: list[EventGrades]
) -> list[EvaluationEvent]:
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
    is_secret = evaluation["set"] == TestSet.HELD_OUT
    advice = {event.event_id: event.recommendation for event in judged if not is_secret}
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
            judge=advice.get(row["event_id"]),
        )
        for row in rows
    ]


def _together(rows: list[RowMapping]) -> Scores:
    """Return the scores of some negotiations as one."""
    scores = [NegotiationScore.model_validate(dict(row)) for row in rows]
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
