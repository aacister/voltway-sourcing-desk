"""Sourcing events and their RFQs, read from the database."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Connection, Select, select

from backend.event_clock import EventClock, read_clock
from backend.negotiation_records import NegotiationRecord, negotiations_of
from backend.statuses import EventStatus
from backend.tables import events, rfqs, users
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
    approved_by: str | None
    approved_at: datetime | None


class EventSummary(BaseModel):
    """An event as the list shows it."""

    id: str
    title: str
    category: str
    status: EventStatus
    manager_name: str
    product: str
    quantity: int
    quote_deadline: date
    delivery_by: date
    budget_usd: Decimal


class Event(BaseModel):
    """An event in full, with its RFQ, its suppliers' threads and any negotiations on them."""

    id: str
    title: str
    category: str
    status: EventStatus
    manager_name: str
    request: str
    opens_on: date
    clock: EventClock
    budget_usd: Decimal
    target_unit_price_usd: Decimal
    walk_away_unit_price_usd: Decimal
    floor_unit_price_usd: Decimal
    rfq: Rfq
    threads: list[Thread]
    negotiations: list[NegotiationRecord]


def all_events(connection: Connection) -> list[EventSummary]:
    """Return every event, in the order they open."""
    details = (rfqs.c.product, rfqs.c.quantity, rfqs.c.quote_deadline, rfqs.c.delivery_by)
    query = (
        _events_with_manager()
        .join(rfqs, rfqs.c.event_id == events.c.id)
        .add_columns(*details)
        .order_by(events.c.opens_on, events.c.id)
    )
    return [EventSummary.model_validate(row) for row in connection.execute(query).mappings()]


def find_event(connection: Connection, event_id: str) -> Event | None:
    """Return an event with its RFQ and threads, or None."""
    query = _events_with_manager().where(events.c.id == event_id)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        return None
    parts = {
        "rfq": find_rfq(connection, event_id),
        "clock": read_clock(connection, event_id),
        "threads": threads_of(connection, event_id),
        "negotiations": negotiations_of(connection, event_id),
    }
    return Event.model_validate({**row, **parts})


def find_rfq(connection: Connection, event_id: str) -> Rfq:
    """Return an event's RFQ."""
    query = select(rfqs).where(rfqs.c.event_id == event_id)
    return Rfq.model_validate(connection.execute(query).mappings().one())


def _events_with_manager() -> Select[Any]:
    """Select events with the name of the category manager who asked for each."""
    return select(events, users.c.name.label("manager_name")).join(
        users, users.c.id == events.c.requested_by
    )
