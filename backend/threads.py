"""The conversation with each supplier: opening it, and sending a message again."""

from datetime import datetime
from typing import NamedTuple
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import Connection, insert, select

from backend.clock import now
from backend.delivery import deliver
from backend.dependencies import AppEngine, SignedInEmail, get_signed_in_user, require_manager
from backend.real_events import IS_REAL
from backend.rfq_message import RfqForSuppliers, rfq_text
from backend.runtime_calls import Unreachable
from backend.statuses import ThreadStatus
from backend.suppliers import refuse_blocked
from backend.tables import events, messages, threads
from backend.thread_records import Sender
from backend.users import User

FIRST_ROUND = 1

router = APIRouter()


class Invitation(NamedTuple):
    """A supplier to invite, with the reason if it is a high-risk one."""

    supplier_id: str
    risk_reason: str | None


def open_threads(
    connection: Connection,
    event_id: str,
    rfq: RfqForSuppliers,
    invitations: list[Invitation],
    sent_at: datetime,
) -> list[int]:
    """Open a thread for each supplier with the RFQ on it. Return the messages to deliver."""
    text = rfq_text(rfq)
    message_ids = []
    for invitation in invitations:
        opened = insert(threads).values(
            event_id=event_id,
            status=ThreadStatus.WAITING_FOR_SUPPLIER,
            negotiation_id=str(uuid4()),
            **invitation._asdict(),
        )
        written = insert(messages).values(
            thread_id=connection.execute(opened.returning(threads.c.id)).scalar_one(),
            round=FIRST_ROUND,
            sender=Sender.VOLTWAY,
            text=text,
            sent_at=sent_at,
            tried_at=now(),
            delivered=False,
        )
        message_ids.append(connection.execute(written.returning(messages.c.id)).scalar_one())
    return message_ids


@router.post(
    "/messages/{message_id}/resend",
    operation_id="resend_message",
    status_code=status.HTTP_204_NO_CONTENT,
)
def resend_message(message_id: int, email: SignedInEmail, engine: AppEngine) -> None:
    """Deliver a message again that didn't reach its supplier."""
    # A short transaction, so that no connection is held while the supplier is reached
    with engine.begin() as connection:
        _check_resend(connection, get_signed_in_user(email, connection), message_id)
    try:
        deliver(engine, message_id)
    except Unreachable as error:
        reason = "The supplier can't be reached right now."
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, reason) from error


def _check_resend(connection: Connection, user: User, message_id: int) -> None:
    """Refuse to send a message again unless it is the manager's, and hasn't arrived."""
    query = (
        select(messages.c.delivered, threads.c.supplier_id, threads.c.status, events.c.category)
        .select_from(messages.join(threads).join(events))
        .where(messages.c.id == message_id, messages.c.sender == Sender.VOLTWAY, IS_REAL)
    )
    sent = connection.execute(query).one_or_none()
    if sent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such message.")
    require_manager(user, sent.category)
    refuse_blocked(connection, sent.supplier_id)
    if sent.status == ThreadStatus.LEFT_OUT:
        raise HTTPException(status.HTTP_409_CONFLICT, "This supplier was left out.")
    if sent.delivered:
        raise HTTPException(status.HTTP_409_CONFLICT, "The supplier already has this message.")
