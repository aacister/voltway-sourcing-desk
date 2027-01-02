"""Sourcing events and their RFQs, read from the database."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import ColumnElement, Connection, Select, select

from backend.award_records import Award, Ending, award_on, ending_of
from backend.comparison_records import (
    ComparedOffer,
    Recommendation,
    are_nearly_tied,
    compared_offers,
    is_sole_source,
    recommendation_on,
)
from backend.event_clock import EventClock, read_clock
from backend.model_calls import RoleCost, costs_by_role
from backend.negotiation_records import NegotiationRecord, negotiations_of
from backend.policy_records import Citation, cited
from backend.question_records import Question, questions_of
from backend.real_events import IS_REAL
from backend.review_records import Review, review_on
from backend.shortlist_records import ShortlistEntry, shortlist_of
from backend.statuses import EventStatus, ThreadStatus
from backend.tables import events, rfqs, stops, threads, users
from backend.thread_records import Thread, threads_of


class Rfq(BaseModel):
    """What suppliers are told, and who approved it."""

    product: str
    specs: dict[str, Any]
    quantity: int
    required_certifications: list[str]
    ship_to: str
    delivery_by: date
    quote_deadline: date
    payment_terms_days: int
    currency: str
    citations: list[Citation]
    few_suppliers_reason: str | None
    approved_by: str | None
    approved_at: datetime | None


class EventSummary(BaseModel):
    """An event as the list shows it. It has no product or dates until it has an RFQ."""

    id: str
    title: str
    category: str
    status: EventStatus
    is_stopped: bool  # The event's own work, or any of its negotiations
    manager_name: str
    product: str | None
    quantity: int | None
    quote_deadline: date | None
    delivery_by: date | None
    budget_usd: Decimal | None


class Event(BaseModel, frozen=True):
    """An event in full, whatever step it has reached."""

    id: str
    title: str
    category: str
    status: EventStatus
    manager_name: str
    request: str
    opens_on: date
    clock: EventClock
    turn: int  # Goes up each time the agents are to work on the whole event
    stop_reason: str | None  # Only while the agents' work on it is stopped
    questions: list[Question]
    budget_usd: Decimal | None
    target_cost_per_unit_usd: Decimal | None
    walk_away_cost_per_unit_usd: Decimal | None
    floor_unit_price_usd: Decimal | None
    rfq: Rfq | None
    shortlist: list[ShortlistEntry]
    threads: list[Thread]
    negotiations: list[NegotiationRecord]
    offers: list[ComparedOffer]  # Empty until every negotiation is over
    is_near_tie: bool
    is_sole_source: bool
    recommendation: Recommendation | None
    review: Review | None
    award: Award | None
    ending: Ending | None
    costs: list[RoleCost]


class PlannedEvent(Event, frozen=True):
    """An event that has an RFQ."""

    rfq: Rfq


def all_events(connection: Connection) -> list[EventSummary]:
    """Return every real event, in the order they open."""
    details = (rfqs.c.product, rfqs.c.quantity, rfqs.c.quote_deadline, rfqs.c.delivery_by)
    query = (
        _events_with_manager()
        .outerjoin(rfqs, rfqs.c.event_id == events.c.id)
        .add_columns(*details)
        .where(IS_REAL)
        .order_by(events.c.opens_on, events.c.id)
    )
    needs_manager = threads.c.status == ThreadStatus.NEEDS_MANAGER
    stopped = set(connection.execute(select(threads.c.event_id).where(needs_manager)).scalars())
    return [
        EventSummary.model_validate(
            {**row, "is_stopped": row["is_stopped"] or row["id"] in stopped}
        )
        for row in connection.execute(query).mappings()
    ]


def find_event[E: Event](
    connection: Connection, event_id: str, kind: type[E], *is_wanted: ColumnElement[bool]
) -> E | None:
    """Return an event, which must have reached the kind asked for, or None."""
    query = _events_with_manager().where(events.c.id == event_id, *is_wanted)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        return None
    on_event = threads_of(connection, event_id)
    offers = compared_offers(connection, event_id, on_event)
    advice = recommendation_on(connection, event_id)
    recommended = advice.supplier_id if advice else None
    parts = {
        "rfq": _rfq_of(connection, event_id),
        "questions": questions_of(connection, event_id),
        "stop_reason": _last_stop(connection, event_id) if row["is_stopped"] else None,
        "clock": read_clock(connection, event_id),
        "shortlist": shortlist_of(connection, event_id),
        "threads": on_event,
        "negotiations": negotiations_of(connection, event_id),
        "offers": offers,
        "is_near_tie": are_nearly_tied(offers),
        "is_sole_source": is_sole_source(on_event),
        "recommendation": advice,
        "review": review_on(connection, event_id, offers, recommended) if advice else None,
        "award": award_on(connection, event_id),
        "ending": ending_of(connection, row),
        "costs": costs_by_role(connection, event_id),
    }
    return kind.model_validate({**row, **parts})


def find_rfq(connection: Connection, event_id: str) -> Rfq:
    """Return the RFQ of an event that has one."""
    rfq = _rfq_of(connection, event_id)
    assert rfq
    return rfq


def _rfq_of(connection: Connection, event_id: str) -> Rfq | None:
    """Return an event's RFQ, or None before it is planned."""
    query = select(rfqs).where(rfqs.c.event_id == event_id)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        return None
    return Rfq.model_validate({**row, "citations": cited(connection, row["citations"])})


def _last_stop(connection: Connection, event_id: str) -> str:
    """Return why the agents' work on the whole event last stopped."""
    on_event = (stops.c.event_id == event_id, stops.c.thread_id.is_(None))
    query = select(stops.c.reason).where(*on_event).order_by(stops.c.id.desc()).limit(1)
    return connection.execute(query).scalar_one()


def _events_with_manager() -> Select[Any]:
    """Select events with the name of the category manager who asked for each."""
    return select(events, users.c.name.label("manager_name")).join(
        users, users.c.id == events.c.requested_by
    )
