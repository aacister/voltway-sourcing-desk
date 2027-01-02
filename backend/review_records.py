"""The review of an award, as it is stored and as people read it."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, StringConstraints
from sqlalchemy import Connection, select

from backend.comparison_records import ComparedOffer
from backend.policy_records import Citation, cited
from backend.statuses import ReviewStatus, Specialist
from backend.tables import model_calls, review_turns, reviews, users

Stripped = Annotated[str, StringConstraints(strip_whitespace=True)]


class Handover(BaseModel):
    """Who a specialist wants to go next, and what it wants to know."""

    to: Specialist
    question: Stripped


class Conclusion(BaseModel):
    """The review's shared view. No supplier means no award."""

    supplier_id: str | None
    view: Stripped
    would_change_it: Stripped
    disagreements: Stripped  # Empty when there are none


class TurnWork(BaseModel):
    """What a specialist says on its turn. It either hands over or concludes."""

    finding: Stripped
    citations: list[str]
    handover: Handover | None
    conclusion: Conclusion | None


class FinishedTurn(BaseModel):
    """A finished turn."""

    turn: int
    specialist: Specialist
    work: TurnWork


class Turn(BaseModel):
    """A finished turn, as people read it."""

    turn: int
    specialist: Specialist
    finding: str
    citations: list[Citation]
    handover: Handover | None


class SharedView(BaseModel):
    """What a review concluded, beside the analyst's recommendation."""

    supplier_id: str | None
    supplier_name: str | None
    agrees_with_analyst: bool
    view: str
    would_change_it: str
    disagreements: str


class Review(BaseModel):
    """The review of an award in full."""

    status: ReviewStatus
    asked_by: str | None  # Nobody when it started by itself
    at_work: Specialist | None  # Only while it runs
    stop_reason: str | None
    turns: list[Turn]
    shared_view: SharedView | None
    cost_usd: Decimal


def turns_of(connection: Connection, review_id: str) -> list[FinishedTurn]:
    """Return a review's finished turns in order."""
    finished = (review_turns.c.review_id == review_id, review_turns.c.refusal.is_(None))
    query = select(review_turns).where(*finished).order_by(review_turns.c.turn)
    return [FinishedTurn.model_validate(row) for row in connection.execute(query).mappings()]


def next_specialist(said: list[FinishedTurn]) -> Specialist:
    """Return whose turn it is: whoever the last one chose, or the cost specialist at first."""
    handover = said[-1].work.handover if said else None
    return handover.to if handover else Specialist.COST


def spent_on_review(connection: Connection, review_id: str) -> Decimal:
    """Return what a review's model calls have cost."""
    query = select(model_calls.c.cost_usd).where(model_calls.c.review_id == review_id)
    return sum(connection.execute(query).scalars(), Decimal(0))


def review_on(
    connection: Connection, event_id: str, offers: list[ComparedOffer], recommended: str | None
) -> Review | None:
    """Return the review of an event's award, or None without one."""
    query = (
        select(reviews, users.c.name)
        .outerjoin(users, users.c.id == reviews.c.asked_by)
        .where(reviews.c.event_id == event_id)
    )
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        return None
    said = turns_of(connection, row[reviews.c.id])
    return Review(
        status=row[reviews.c.status],
        asked_by=row[users.c.name],
        at_work=next_specialist(said) if row[reviews.c.status] == ReviewStatus.RUNNING else None,
        stop_reason=row[reviews.c.stop_reason],
        turns=_as_read(connection, said),
        shared_view=_shared_view(said, offers, recommended),
        cost_usd=spent_on_review(connection, row[reviews.c.id]),
    )


def _as_read(connection: Connection, said: list[FinishedTurn]) -> list[Turn]:
    """Return turns with the titles of the sections they cite, all looked up at once."""
    ids = {section for each in said for section in each.work.citations}
    sections = cited(connection, list(ids))
    return [
        Turn(
            turn=each.turn,
            specialist=each.specialist,
            finding=each.work.finding,
            citations=[section for section in sections if section.id in each.work.citations],
            handover=each.work.handover,
        )
        for each in said
    ]


def _shared_view(
    said: list[FinishedTurn], offers: list[ComparedOffer], recommended: str | None
) -> SharedView | None:
    """Return what the last turn concluded, if it did."""
    conclusion = said[-1].work.conclusion if said else None
    if conclusion is None:
        return None
    names = {offer.supplier_id: offer.supplier_name for offer in offers}
    return SharedView(
        supplier_name=names[conclusion.supplier_id] if conclusion.supplier_id else None,
        agrees_with_analyst=conclusion.supplier_id == recommended,
        **conclusion.model_dump(),
    )
