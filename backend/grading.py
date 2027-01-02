"""A person's own grades for 20 messages, to find out whether the judge can be trusted."""

from collections import Counter
from typing import Any
from zlib import crc32

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Connection, RowMapping, insert, select
from sqlalchemy.exc import IntegrityError

from backend.clock import now
from backend.dependencies import Database, SignedIn
from backend.judge import Grade
from backend.judge_records import JudgeGrade
from backend.judging import IS_GRADED
from backend.statuses import Contestant, EvaluationStatus, TestSet
from backend.tables import (
    evaluation_events,
    evaluations,
    events,
    human_grades,
    judge_grades,
    messages,
    negotiation_scores,
    suppliers,
    threads,
)
from backend.thread_records import Message, Sender, read_threads

SAMPLE = 20
CLOSE = 1  # Grades this far apart still agree

router = APIRouter(prefix="/evaluations/{evaluation_id}/grading")


class Said(BaseModel):
    """A message as the supplier saw it."""

    round: int
    sender: Sender
    text: str


class SampledMessage(BaseModel):
    """A message to grade. The judge's grade shows only beside a person's."""

    id: int
    event_title: str
    supplier_name: str
    round: int
    before: list[Said]
    text: str
    your_grade: int | None
    judge: JudgeGrade | None


class Grading(BaseModel):
    """The messages to grade, and how often the judge agreed within one point."""

    messages: list[SampledMessage]
    compared: int
    agreed: int


class YourGrade(BaseModel):
    """A person's grade."""

    grade: Grade


@router.get("", operation_id="get_grading")
def get_grading(evaluation_id: str, _: SignedIn, database: Database) -> Grading:
    """Return the messages to grade, in an order that says nothing about them."""
    sample = _sample(database, evaluation_id)
    found = read_threads(database, [row["thread_id"] for row in sample])
    pairs = _pairs(sample)
    return Grading(
        messages=[_shown(row, found[row["thread_id"]].messages) for row in sample],
        compared=len(pairs),
        agreed=sum(abs(yours - judges) <= CLOSE for yours, judges in pairs),
    )


@router.post("/{message_id}", operation_id="grade_message", status_code=status.HTTP_204_NO_CONTENT)
def grade_message(
    evaluation_id: str, message_id: int, yours: YourGrade, user: SignedIn, database: Database
) -> None:
    """Record a person's grade. It stands, since the judge's is shown from then on."""
    if message_id not in {row["id"] for row in _sample(database, evaluation_id)}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This message isn't one to grade.")
    record = {"message_id": message_id, "graded_by": user.id, "graded_at": now()}
    try:
        database.execute(insert(human_grades).values(record | yours.model_dump()))
    except IntegrityError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "This message has its grade.") from error


def awaiting_a_person(connection: Connection, evaluation_id: str) -> set[int]:
    """Return the messages whose judge's grade nobody may see yet."""
    return {row["id"] for row in _sampled(connection, evaluation_id) if row["your_grade"] is None}


def _sample(connection: Connection, evaluation_id: str) -> list[RowMapping]:
    """Return the messages to grade, for an evaluation that has any."""
    query = select(evaluations.c.set, evaluations.c.contestant, evaluations.c.status)
    found = connection.execute(query.where(evaluations.c.id == evaluation_id)).one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such evaluation.")
    if found.set == TestSet.HELD_OUT:
        reason = "The held-out set is only for scoring, so its messages are never shown."
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    if (found.contestant, found.status) != (Contestant.AGENTS, EvaluationStatus.FINISHED):
        reason = "Only a finished evaluation of the agents has messages to grade."
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    return _sampled(connection, evaluation_id)


def _sampled(connection: Connection, evaluation_id: str) -> list[RowMapping]:
    """Return 20 of an evaluation's messages, always the same, spread over styles and rounds."""
    query = (
        select(
            messages.c.id,
            messages.c.thread_id,
            messages.c.round,
            negotiation_scores.c.style,
            events.c.title.label("event_title"),
            suppliers.c.name.label("supplier_name"),
            human_grades.c.grade.label("your_grade"),
            judge_grades.c.grade,
            judge_grades.c.hints,
            judge_grades.c.reason,
        )
        .join(threads, threads.c.id == messages.c.thread_id)
        .join(negotiation_scores, negotiation_scores.c.thread_id == threads.c.id)
        .join(suppliers, suppliers.c.id == threads.c.supplier_id)
        .join(events, events.c.id == threads.c.event_id)
        .join(evaluation_events, evaluation_events.c.event_id == events.c.id)
        .outerjoin(human_grades, human_grades.c.message_id == messages.c.id)
        .outerjoin(judge_grades, judge_grades.c.message_id == messages.c.id)
        .where(evaluation_events.c.evaluation_id == evaluation_id, IS_GRADED)
    )
    found = connection.execute(query).mappings().all()
    left = sorted(found, key=lambda row: crc32(str(row["id"]).encode()))
    chosen: list[RowMapping] = []
    styles: Counter[str] = Counter()
    rounds: Counter[int] = Counter()
    while left and len(chosen) < SAMPLE:
        rarest = min(left, key=lambda row: styles[row["style"]] + rounds[row["round"]])
        left.remove(rarest)
        chosen.append(rarest)
        styles[rarest["style"]] += 1
        rounds[rarest["round"]] += 1
    return chosen


def _shown(row: RowMapping, written: list[Message]) -> SampledMessage:
    """Return a message as it may be graded, after what was said before it."""
    said = [Said.model_validate(m.model_dump()) for m in written if m.id <= row["id"]]
    may_compare = row["your_grade"] is not None and row["reason"] is not None
    shown: dict[str, Any] = {
        **row,
        "before": [m for m in said if m.round < row["round"]],
        "text": next(
            m.text for m in said if m.round == row["round"] and m.sender == Sender.VOLTWAY
        ),
        "judge": JudgeGrade.model_validate(dict(row)) if may_compare else None,
    }
    return SampledMessage.model_validate(shown)


def _pairs(sample: list[RowMapping]) -> list[tuple[int, int]]:
    """Return a person's grade and the judge's, for each message that has both."""
    grades = [(row["your_grade"], row["grade"]) for row in sample]
    return [(yours, judges) for yours, judges in grades if yours is not None and judges is not None]
