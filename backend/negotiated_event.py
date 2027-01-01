"""What a negotiation needs of its event. Each query is a trip to Supabase, so it reads no more."""

from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.event_clock import EventClock, read_clock
from backend.event_records import Rfq, find_rfq
from backend.tables import events


class NegotiatedEvent(BaseModel, frozen=True):
    """An event whose RFQ and prices a category manager has approved."""

    id: str
    clock: EventClock
    target_cost_per_unit_usd: Decimal
    walk_away_cost_per_unit_usd: Decimal
    floor_unit_price_usd: Decimal
    rfq: Rfq


def read_negotiated_event(connection: Connection, event_id: str) -> NegotiatedEvent:
    """Return an event that has negotiations."""
    query = select(
        events.c.id,
        events.c.target_cost_per_unit_usd,
        events.c.walk_away_cost_per_unit_usd,
        events.c.floor_unit_price_usd,
    )
    row = connection.execute(query.where(events.c.id == event_id)).mappings().one()
    clock = read_clock(connection, event_id)
    return NegotiatedEvent.model_validate(
        {**row, "clock": clock, "rfq": find_rfq(connection, event_id)}
    )
