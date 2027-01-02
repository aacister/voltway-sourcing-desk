"""Delivers messages to suppliers, again if one goes unanswered."""

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import Connection, Engine, select, update

from backend.clock import now
from backend.event_records import find_rfq
from backend.rfq_message import rfq_for_suppliers
from backend.runtime_calls import Unreachable
from backend.statuses import ThreadStatus
from backend.supplier_service import SupplierMessage, deliver_message
from backend.tables import messages, threads
from backend.thread_records import UNANSWERED, Sender, offer_in

RETRY_AFTER = timedelta(seconds=30)  # Real time. The Sim ignores a message it is still answering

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
    if message is None:
        return
    deliver_message(message)
    with engine.begin() as connection:
        mark_delivered(connection, message_id)


def mark_delivered(connection: Connection, message_id: int) -> None:
    """Record that a message reached the other side."""
    connection.execute(update(messages).where(messages.c.id == message_id).values(delivered=True))


def claim_unanswered(connection: Connection) -> list[int]:
    """Return the messages to deliver again, each marked as tried so that it is claimed once."""
    claim = (
        update(messages)
        .where(UNANSWERED, messages.c.tried_at < now() - RETRY_AFTER)
        .values(tried_at=now())
    )
    return list(connection.execute(claim.returning(messages.c.id)).scalars())


def _message(connection: Connection, message_id: int) -> SupplierMessage | None:
    """Return a message as its supplier receives it, or nothing if the supplier is left out."""
    query = select(messages, threads.c.event_id, threads.c.supplier_id, threads.c.status)
    sent = (
        connection.execute(query.join(threads).where(messages.c.id == message_id)).mappings().one()
    )
    if sent["status"] == ThreadStatus.LEFT_OUT:
        return None
    rfq = rfq_for_suppliers(find_rfq(connection, sent["event_id"]))
    offers = _our_offers(connection, sent["thread_id"], sent["round"])
    return SupplierMessage.model_validate({**sent, "rfq": rfq, "offers": offers})


def _our_offers(connection: Connection, thread_id: int, up_to_round: int) -> list[dict[str, Any]]:
    """Return our offers on a thread up to a round, oldest first."""
    ours = select(messages).where(
        messages.c.thread_id == thread_id,
        messages.c.sender == Sender.VOLTWAY,
        messages.c.round <= up_to_round,
    )
    found = connection.execute(ours.order_by(messages.c.round)).mappings()
    return [offer for row in found if (offer := offer_in(row))]
