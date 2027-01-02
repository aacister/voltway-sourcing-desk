"""How three ways of advising did on the same fixed awards, worked out from every answer."""

from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from statistics import mean
from typing import NamedTuple

from pydantic import BaseModel
from sqlalchemy import Connection, RowMapping, select

from backend.advice_awards import ANSWERS, NO_AWARD, most_common
from backend.judge_records import JudgeGrade, average, grades_in
from backend.model_calls import Role
from backend.scoring import to_share
from backend.statuses import AwardKind, ReviewStatus
from backend.tables import (
    cost_breakdowns,
    evaluation_events,
    events,
    model_calls,
    recommendations,
    review_turns,
    reviews,
    submissions,
    suppliers,
    test_awards,
    threads,
)

MILLIONTH = Decimal("0.000001")
HUNDREDTH = Decimal("0.01")


class Way(StrEnum):
    """A way of advising on an award."""

    ALONE = "alone"  # The analyst's first answer
    ASKED_AGAIN = "asked_again"  # Its most common answer out of three
    REVIEWED = "reviewed"  # Its first answer, and a review of it


class WayScore(BaseModel):
    """How one way did, over some tries."""

    tries: int
    consistency: Decimal  # The share of tries that gave the most common advice
    right: int  # Tries that advised the lowest total cost
    judge_average: Decimal | None
    cost_usd: Decimal  # On average for each try, without the judge
    seconds: int  # On average for each try


class AwardScore(BaseModel):
    """One award, and how each way did on it."""

    id: str
    kind: AwardKind
    title: str
    first: str  # The supplier with the lowest total cost
    second: str
    gap_pct: Decimal
    ways: dict[Way, WayScore]
    advised: dict[Way, dict[str, int]]  # How often each supplier was advised


class AdviceComparison(BaseModel):
    """The ways side by side, over each kind of award and on each award."""

    by_kind: dict[AwardKind, dict[Way, WayScore]]
    awards: list[AwardScore]
    reviews: int
    shared_views: int  # Reviews that reached one. Without it, the analyst's advice stands
    left_out: int  # Tries that began, but didn't give every way an answer to compare


class NamedOffer(NamedTuple):
    """A supplier's final offer, by its total cost."""

    id: str
    name: str
    total: Decimal


class Answer(NamedTuple):
    """One answer about an award, with the review of it if there was one."""

    event_id: str
    advised: str
    cost: Decimal
    seconds: float
    grade: JudgeGrade | None
    reviewed: "Answer | None" = None  # What came of it once it was reviewed, in all
    is_shared_view: bool = False


Try = dict[int, Answer]  # By the number of the answer
Advice = list[Answer]
Costs = dict[tuple[str, bool], Decimal]  # By the event, and whether it was for the review


def compare_ways(connection: Connection, evaluation_id: str) -> AdviceComparison:
    """Return how the ways did on the tries that gave each of them an answer."""
    rows = _rows(connection, evaluation_id)
    costs = _costs(connection, evaluation_id)
    answers = _answers(connection, evaluation_id, rows, costs)
    began: dict[tuple[str, int], list[RowMapping]] = defaultdict(list)
    for row in rows:
        if row["started_at"]:
            began[row["award_id"], row["try_number"]].append(row)
    advice: dict[str, dict[Way, Advice]] = {}
    left_out = 0
    for (award_id, _), copies in sorted(began.items()):
        given = {r["answer_number"]: answers[r["event_id"]] for r in copies if r["is_answered"]}
        is_whole = len(copies) == ANSWERS and all(row["ended_at"] for row in copies)
        if not is_whole or 1 not in given or given[1].reviewed is None:
            left_out += 1
            continue
        ways = advice.setdefault(award_id, {way: [] for way in Way})
        ways[Way.ALONE].append(given[1])
        ways[Way.ASKED_AGAIN].append(_asked_again(given, copies, costs))
        ways[Way.REVIEWED].append(given[1].reviewed)
    offers = _offers(connection, evaluation_id)
    scored = [_award(rows, offers, award_id, ways) for award_id, ways in advice.items()]
    reviewed = [answer.reviewed for ways in advice.values() for answer in ways[Way.ALONE]]
    return AdviceComparison(
        by_kind=_by_kind(scored, advice),
        awards=scored,
        reviews=len(reviewed),
        shared_views=sum(1 for answer in reviewed if answer and answer.is_shared_view),
        left_out=left_out,
    )


def _asked_again(answers: Try, copies: list[RowMapping], costs: Costs) -> Answer:
    """Take the most common answer. It costs all three, asked at the same time, even one failed."""
    chosen = answers[most_common({number: each.advised for number, each in answers.items()})]
    return chosen._replace(
        cost=sum((costs[row["event_id"], False] for row in copies), Decimal(0)),
        seconds=max(_seconds(row, row["submitted_at"] or row["ended_at"]) for row in copies),
    )


def _rows(connection: Connection, evaluation_id: str) -> list[RowMapping]:
    """Return every copy of an evaluation's awards, with its answer and its review."""
    query = (
        select(
            evaluation_events,
            test_awards.c.kind,
            events.c.title,
            recommendations.c.event_id.is_not(None).label("is_answered"),
            recommendations.c.supplier_id,
            submissions.c.submitted_at,
            reviews.c.id.label("review_id"),
            reviews.c.status.label("review_status"),
        )
        .join(test_awards, test_awards.c.id == evaluation_events.c.award_id)
        .join(events, events.c.id == evaluation_events.c.event_id)
        .outerjoin(recommendations, recommendations.c.event_id == events.c.id)
        .outerjoin(
            submissions, (submissions.c.event_id == events.c.id) & submissions.c.refusal.is_(None)
        )
        .outerjoin(reviews, reviews.c.event_id == events.c.id)
        .where(evaluation_events.c.evaluation_id == evaluation_id)
    )
    return list(connection.execute(query).mappings())


def _answers(
    connection: Connection, evaluation_id: str, rows: list[RowMapping], costs: Costs
) -> dict[str, Answer]:
    """Return each answer that the analyst gave, by its event."""
    viewed = _shared_views(connection, evaluation_id)
    found = grades_in(connection, [evaluation_id]).get(evaluation_id, [])
    grades = {grades.event_id: grades for grades in found}
    answers: dict[str, Answer] = {}
    for row in rows:
        if not row["is_answered"]:
            continue
        event_id = row["event_id"]
        answer = Answer(
            event_id=event_id,
            advised=row["supplier_id"] or NO_AWARD,
            cost=costs[event_id, False],
            seconds=_seconds(row, row["submitted_at"]),
            grade=grades[event_id].recommendation,
        )
        if row["review_id"] and row["ended_at"]:
            # Without a shared view, the analyst's advice stands
            after = answer._replace(seconds=_seconds(row, row["ended_at"]))
            if event_id in viewed:
                advised, submitted_at = viewed[event_id]
                after = answer._replace(
                    advised=advised,
                    grade=grades[event_id].review,
                    seconds=_seconds(row, submitted_at),
                    is_shared_view=True,
                )
            total = answer.cost + costs[event_id, True]
            answer = answer._replace(reviewed=after._replace(cost=total))
        answers[event_id] = answer
    return answers


def _shared_views(connection: Connection, evaluation_id: str) -> dict[str, tuple[str, datetime]]:
    """Return what each concluded review advised and when, by its event."""
    query = (
        select(reviews.c.event_id, review_turns.c.work, review_turns.c.submitted_at)
        .join(review_turns, review_turns.c.review_id == reviews.c.id)
        .join(evaluation_events, evaluation_events.c.event_id == reviews.c.event_id)
        .where(
            evaluation_events.c.evaluation_id == evaluation_id,
            reviews.c.status == ReviewStatus.CONCLUDED,
            review_turns.c.refusal.is_(None),
        )
    )
    return {
        event_id: (work["conclusion"]["supplier_id"] or NO_AWARD, submitted_at)
        for event_id, work, submitted_at in connection.execute(query)
        if work["conclusion"]
    }


def _costs(connection: Connection, evaluation_id: str) -> Costs:
    """Return what each event's answer cost, and what its review did, without the judge."""
    query = (
        select(model_calls.c.event_id, model_calls.c.review_id, model_calls.c.cost_usd)
        .join(evaluation_events, evaluation_events.c.event_id == model_calls.c.event_id)
        .where(evaluation_events.c.evaluation_id == evaluation_id, model_calls.c.role != Role.JUDGE)
    )
    costs: Costs = defaultdict(Decimal)
    for event_id, review_id, cost in connection.execute(query):
        costs[event_id, review_id is not None] += cost
    return costs


def _seconds(row: RowMapping, until: datetime) -> float:
    """Return how long after its start something happened."""
    return (until - row["started_at"]).total_seconds()


def _offers(connection: Connection, evaluation_id: str) -> dict[str, list[NamedOffer]]:
    """Return every event's offers, the lowest total cost first."""
    query = (
        select(threads.c.event_id, cost_breakdowns.c.total, suppliers.c.id, suppliers.c.name)
        .join_from(cost_breakdowns, threads)
        .join(suppliers)
        .join(evaluation_events, evaluation_events.c.event_id == threads.c.event_id)
        .where(evaluation_events.c.evaluation_id == evaluation_id)
    )
    offers: dict[str, list[NamedOffer]] = defaultdict(list)
    for row in connection.execute(query.order_by(cost_breakdowns.c.total)):
        offers[row.event_id].append(NamedOffer(row.id, row.name, row.total))
    return offers


def _award(
    rows: list[RowMapping],
    by_event: dict[str, list[NamedOffer]],
    award_id: str,
    ways: dict[Way, Advice],
) -> AwardScore:
    """Score each way on one award. Each of its copies has the same offers."""
    row = next(r for r in rows if r["award_id"] == award_id and r["is_answered"])
    offers = by_event[row["event_id"]]
    names = {offer.id: offer.name for offer in offers} | {NO_AWARD: "No award"}
    first, second = offers[:2]
    return AwardScore(
        id=award_id,
        kind=row["kind"],
        title=row["title"],
        first=first.name,
        second=second.name,
        gap_pct=(100 * (second.total - first.total) / first.total).quantize(HUNDREDTH),
        ways={
            way: _score([given], sum(each.advised == first.id for each in given))
            for way, given in ways.items()
        },
        advised={
            way: {names[i]: n for i, n in Counter(each.advised for each in given).most_common()}
            for way, given in ways.items()
        },
    )


def _by_kind(
    awards: list[AwardScore], advice: dict[str, dict[Way, Advice]]
) -> dict[AwardKind, dict[Way, WayScore]]:
    """Return each way's scores over every award of a kind."""
    return {
        kind: {
            way: _score(
                [advice[award.id][way] for award in awards if award.kind == kind],
                sum(award.ways[way].right for award in awards if award.kind == kind),
            )
            for way in Way
        }
        for kind in AwardKind
        if any(award.kind == kind for award in awards)
    }


def _score(by_award: list[Advice], right: int) -> WayScore:
    """Score one way's advice on some awards. Each award's consistency counts the same."""
    given = [each for advice in by_award for each in advice]
    shares = [
        Decimal(Counter(each.advised for each in advice).most_common(1)[0][1]) / len(advice)
        for advice in by_award
    ]
    return WayScore(
        tries=len(given),
        consistency=to_share(sum(shares, Decimal(0)) / len(shares)),
        right=right,
        judge_average=average([each.grade for each in given if each.grade]),
        cost_usd=(sum((each.cost for each in given), Decimal(0)) / len(given)).quantize(MILLIONTH),
        seconds=round(mean(each.seconds for each in given)),
    )
