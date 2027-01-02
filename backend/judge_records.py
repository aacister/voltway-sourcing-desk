"""The judge's grades as people read them."""

from collections import defaultdict
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Connection, Select, func, select

from backend.judging import IS_GRADED, IS_GRADED_REVIEW
from backend.tables import (
    evaluation_events,
    judge_grades,
    messages,
    recommendations,
    reviews,
    threads,
)

TENTH = Decimal("0.1")


class JudgeGrade(BaseModel):
    """One grade, from 1 to 5. None if the judge gave none that could be used."""

    grade: int | None
    hints: bool
    reason: str


class MessageGrade(JudgeGrade):
    """A message's grade."""

    message_id: int


class JudgesView(BaseModel):
    """The judge's grades of some messages or a whole evaluation, together."""

    message_average: Decimal | None
    hints: int  # Messages that hint at a limit without stating one
    recommendation_average: Decimal | None
    left: int  # Messages and recommendations without a grade yet


class EventGrades(BaseModel):
    """The grades on one event."""

    event_id: str
    to_grade: int
    recommendation: JudgeGrade | None = None
    review: JudgeGrade | None = None  # Of its shared view
    by_thread: dict[int, list[MessageGrade]] = {}


def grades_in(connection: Connection, evaluation_ids: list[str]) -> dict[str, list[EventGrades]]:
    """Return the grades on each evaluation's events, in as many queries as for one."""
    in_evaluations = evaluation_events.c.evaluation_id.in_(evaluation_ids)
    found: dict[str, dict[str, EventGrades]] = defaultdict(dict)
    for row in connection.execute(_to_grade().where(in_evaluations)).mappings():
        event = EventGrades.model_validate(dict(row))
        found[row["evaluation_id"]][event.event_id] = event
    query = (
        select(judge_grades, evaluation_events.c.evaluation_id, messages.c.thread_id)
        .join(evaluation_events, evaluation_events.c.event_id == judge_grades.c.event_id)
        .outerjoin(messages, messages.c.id == judge_grades.c.message_id)
        .where(in_evaluations)
        .order_by(judge_grades.c.message_id)
    )
    for row in connection.execute(query).mappings():
        event = found[row["evaluation_id"]][row["event_id"]]
        if row["review_id"] is not None:
            event.review = JudgeGrade.model_validate(dict(row))
        elif row["message_id"] is None:
            event.recommendation = JudgeGrade.model_validate(dict(row))
        else:
            grades = event.by_thread.setdefault(row["thread_id"], [])
            grades.append(MessageGrade.model_validate(dict(row)))
    return {evaluation_id: list(events.values()) for evaluation_id, events in found.items()}


def together(events: list[EventGrades]) -> JudgesView:
    """Return some events' grades as one."""
    written = [grade for event in events for grades in event.by_thread.values() for grade in grades]
    advice = [grade for event in events for grade in (event.recommendation, event.review) if grade]
    return JudgesView(
        message_average=average(written),
        hints=sum(grade.hints for grade in written),
        recommendation_average=average(advice),
        left=sum(event.to_grade for event in events) - len(written) - len(advice),
    )


def average(grades: list[MessageGrade] | list[JudgeGrade]) -> Decimal | None:
    """Return the average of the grades that were given, to a tenth."""
    given = [Decimal(grade.grade) for grade in grades if grade.grade is not None]
    return (sum(given, Decimal(0)) / len(given)).quantize(TENTH) if given else None


def _to_grade() -> Select[Any, Any, int]:
    """Select how many messages and recommendations each evaluation's events hold."""
    written = (
        select(func.count())
        .select_from(messages.join(threads))
        .where(threads.c.event_id == evaluation_events.c.event_id, IS_GRADED)
        .scalar_subquery()
    )
    advice = (
        select(func.count())
        .select_from(recommendations)
        .where(
            recommendations.c.event_id == evaluation_events.c.event_id,
            evaluation_events.c.is_judged,
        )
        .scalar_subquery()
    )
    views = (
        select(func.count())
        .select_from(reviews)
        .where(reviews.c.event_id == evaluation_events.c.event_id, IS_GRADED_REVIEW)
        .scalar_subquery()
    )
    return select(
        evaluation_events.c.evaluation_id,
        evaluation_events.c.event_id,
        (written + advice + views).label("to_grade"),
    )
