"""Delivers messages to suppliers, again if one goes unanswered."""

import logging
from datetime import timedelta

from sqlalchemy import Connection, Engine, exists, select, update

from backend.clock import now
from backend.event_records import find_rfq
from backend.rfq_message import rfq_for_suppliers
from backend.runtime_calls import Unreachable
from backend.statuses import SupplierStatus
from backend.supplier_service import SupplierMessage, deliver_message
from backend.tables import messages, suppliers, threads
from backend.thread_records import Sender, offer_in

RETRY_AFTER = timedelta(seconds=30)  # Real time. The Sim answers at once, with a time it is due

log = logging.getLogger(__name__)


def deliver_all(engine: Engine, message_ids: list[int]) -> None:
    """Deliver messages that are already committed. Once one fails, the rest are tried later too."""
    for message_id in message_ids:
        try:
            deliver(engine, message_id)
        except Unreachable as error:
            log.warning("Message %s was not delivered: %r", message_id, error.__cause__)
            return  # They all go to the one Sim, and waiting on it would hold up the heartbeat


def deliver(engine: Engine, message_id: int) -> None:
    """Deliver a message, holding no connection while the supplier is reached."""
    with engine.begin() as connection:
        message = _message(connection, message_id)
    deliver_message(message)
    with engine.begin() as connection:
        mark_delivered(connection, message_id)


def mark_delivered(connection: Connection, message_id: int) -> None:
    """Record that a message reached the other side."""
    connection.execute(update(messages).where(messages.c.id == message_id).values(delivered=True))


def claim_unanswered(connection: Connection) -> list[int]:
    """Return the messages to deliver again, each marked as tried so that it is claimed once."""
    reply = messages.alias()
    is_answered = exists().where(
        reply.c.thread_id == messages.c.thread_id,
        reply.c.round == messages.c.round,
        reply.c.sender == Sender.SUPPLIER,
    )
    not_blocked = (
        select(threads.c.id).join(suppliers).where(suppliers.c.status != SupplierStatus.BLOCKED)
    )
    claim = (
        update(messages)
        .where(
            messages.c.sender == Sender.VOLTWAY,
            messages.c.tried_at < now() - RETRY_AFTER,
            messages.c.thread_id.in_(not_blocked),
            ~is_answered,
        )
        .values(tried_at=now())
    )
    return list(connection.execute(claim.returning(messages.c.id)).scalars())


def _message(connection: Connection, message_id: int) -> SupplierMessage:
    """Return a message as its supplier receives it."""
    query = select(messages, threads.c.event_id, threads.c.supplier_id).join(threads)
    sent = connection.execute(query.where(messages.c.id == message_id)).mappings().one()
    rfq = rfq_for_suppliers(find_rfq(connection, sent["event_id"]))
    return SupplierMessage.model_validate({**sent, "rfq": rfq, "offer": offer_in(sent)})
