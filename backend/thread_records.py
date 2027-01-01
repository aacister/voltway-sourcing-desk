"""The conversation with each invited supplier, read from the database."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel
from sqlalchemy import ColumnElement, Connection, RowMapping, and_, exists, select

from backend.statuses import SupplierStatus, ThreadStatus
from backend.tables import messages, suppliers, threads, users

OFFER_PREFIX = "offer_"


class Sender(StrEnum):
    """Which side wrote a message."""

    VOLTWAY = "voltway"
    SUPPLIER = "supplier"


# A reply that the event's clock hasn't reached. Nobody at Voltway may see it yet.
ON_ITS_WAY = and_(messages.c.sender == Sender.SUPPLIER, messages.c.delivered.is_(False))

# One that someone still waits for. Needs the thread joined.
IS_AWAITED = and_(ON_ITS_WAY, threads.c.status != ThreadStatus.LEFT_OUT)

# A message of ours that has no reply yet, not even one on its way. A supplier that is blocked or
# left out owes none.
_reply = messages.alias()
_thread = threads.alias()
UNANSWERED = and_(
    messages.c.sender == Sender.VOLTWAY,
    messages.c.thread_id.in_(
        select(_thread.c.id)
        .join(suppliers)
        .where(
            suppliers.c.status != SupplierStatus.BLOCKED,
            _thread.c.status != ThreadStatus.LEFT_OUT,
        )
    ),
    ~exists()
    .where(
        _reply.c.thread_id == messages.c.thread_id,
        _reply.c.round == messages.c.round,
        _reply.c.sender == Sender.SUPPLIER,
    )
    .correlate(messages),
)


class Offer(BaseModel):
    """What one side offers, beside the text that says it."""

    unit_price: Decimal
    currency: str
    quantity: int
    incoterm: str
    lead_time_days: int
    payment_terms_days: int


class Message(BaseModel):
    """One message. Delivered says whether it reached the other side."""

    id: int
    round: int
    sender: Sender
    text: str
    sent_at: datetime
    delivered: bool
    offer: Offer | None


class Thread(BaseModel):
    """The conversation with one supplier, oldest message first."""

    id: int
    supplier_id: str
    supplier_name: str
    status: ThreadStatus
    risk_reason: str | None
    left_out_reason: str | None
    left_out_by: str | None
    left_out_at: datetime | None
    messages: list[Message]


def threads_of(connection: Connection, event_id: str) -> list[Thread]:
    """Return an event's threads by supplier name."""
    return _threads_where(connection, threads.c.event_id == event_id)


def read_thread(connection: Connection, thread_id: int) -> Thread:
    """Return one thread, which must exist."""
    [thread] = _threads_where(connection, threads.c.id == thread_id)
    return thread


def read_threads(connection: Connection, thread_ids: list[int]) -> dict[int, Thread]:
    """Return some threads by id, in as many queries as for one."""
    return {
        thread.id: thread for thread in _threads_where(connection, threads.c.id.in_(thread_ids))
    }


def _threads_where(connection: Connection, is_wanted: ColumnElement[bool]) -> list[Thread]:
    """Return the threads wanted, by supplier name."""
    query = (
        select(threads, suppliers.c.name.label("supplier_name"), users.c.name.label("user_name"))
        .join(suppliers)
        .outerjoin(users, users.c.id == threads.c.left_out_by)
        .where(is_wanted)
        .order_by(suppliers.c.name)
    )
    written = _messages_by_thread(connection, is_wanted)
    return [
        Thread.model_validate(
            {**row, "left_out_by": row["user_name"], "messages": written[row["id"]]}
        )
        for row in connection.execute(query).mappings()
    ]


def offer_columns(offer: Offer) -> dict[str, Any]:
    """Return an offer as values for a table that holds offers."""
    return {OFFER_PREFIX + name: value for name, value in offer}


def _messages_by_thread(
    connection: Connection, is_wanted: ColumnElement[bool]
) -> dict[int, list[Message]]:
    """Return the messages on the threads wanted, oldest first, without replies on their way."""
    query = select(messages).join(threads).where(is_wanted, ~ON_ITS_WAY).order_by(messages.c.id)
    written = defaultdict(list)
    for row in connection.execute(query).mappings():
        message = Message.model_validate({**row, "offer": offer_in(row)})
        written[row["thread_id"]].append(message)
    return written


def offer_in(row: RowMapping) -> dict[str, Any] | None:
    """Return the offer in a row, or None."""
    if row["offer_unit_price"] is None:
        return None
    return {name: row[OFFER_PREFIX + name] for name in Offer.model_fields}
