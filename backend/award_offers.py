"""Puts a fixed award's final offers on an event, as if it had just been negotiated."""

from uuid import uuid4

from sqlalchemy import Connection, insert, select

from backend.comparisons import compare_when_over
from backend.event_steps import move_on
from backend.statuses import EventStatus
from backend.tables import events, messages, test_awards, threads
from backend.thread_records import Offer, Sender, offer_columns

AWARDS_AT_ONCE = 6  # Nobody negotiates, so each needs the database less than a whole event does
LAST_ROUND = 6


def place_offers(connection: Connection, event_id: str, award_id: str) -> None:
    """End an event's negotiations as the award says, and hand it to the analyst."""
    move_on(connection, event_id, EventStatus.WAITING_FOR_RFQ_APPROVAL, EventStatus.NEGOTIATING)
    time = select(events.c.clock_time).where(events.c.id == event_id)
    sent_at = connection.execute(time).scalar_one()
    outcomes = select(test_awards.c.outcomes).where(test_awards.c.id == award_id)
    for outcome in connection.execute(outcomes).scalar_one():
        thread = {
            "event_id": event_id,
            "supplier_id": outcome["supplier_id"],
            "status": outcome["status"],
            "negotiation_id": str(uuid4()),
        }
        thread_id = connection.execute(
            insert(threads).values(thread).returning(threads.c.id)
        ).scalar_one()
        last = {
            "thread_id": thread_id,
            "round": LAST_ROUND,
            "sender": Sender.SUPPLIER,
            "text": "Our latest offer.",
            "sent_at": sent_at,
            "delivered": True,
        }
        offer = offer_columns(Offer.model_validate(outcome))
        connection.execute(insert(messages).values(last | offer))
    compare_when_over(connection, event_id)
