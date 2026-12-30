"""The conversation with each supplier: opening it, delivering messages and receiving replies."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, StringConstraints, ValidationError
from sqlalchemy import ColumnElement, Connection, Engine, insert, select, update

from backend.clock import now
from backend.dependencies import (
    AppEngine,
    Database,
    SignedInEmail,
    get_signed_in_user,
    require_manager,
)
from backend.event_records import find_event
from backend.rfq_message import RfqForSuppliers, rfq_for_suppliers, rfq_text
from backend.runtime_calls import Unreachable
from backend.statuses import ThreadStatus
from backend.supplier_service import SupplierMessage, deliver_message
from backend.suppliers import refuse_blocked
from backend.tables import messages, threads
from backend.thread_records import Offer, Sender, offer_columns
from backend.users import User
from backend.webhook import SIGNATURE_HEADER, is_signed

router = APIRouter()
log = logging.getLogger(__name__)


class Invitation(BaseModel):
    """A supplier to invite, with the reason if it is a high-risk one."""

    supplier_id: str
    risk_reason: Annotated[str, StringConstraints(strip_whitespace=True)] | None


class Reply(BaseModel):
    """A supplier's reply to the last message on its thread."""

    thread_id: int
    text: str
    offer: Offer


def open_threads(
    connection: Connection, event_id: str, rfq: RfqForSuppliers, invitations: list[Invitation]
) -> dict[int, SupplierMessage]:
    """Open a thread for each supplier with the RFQ on it. Return the messages to deliver, by id."""
    text = rfq_text(rfq)
    outgoing = {}
    for invitation in invitations:
        opened = insert(threads).values(
            event_id=event_id, status=ThreadStatus.WAITING_FOR_SUPPLIER, **invitation.model_dump()
        )
        thread_id = connection.execute(opened.returning(threads.c.id)).scalar_one()
        written = insert(messages).values(
            thread_id=thread_id, sender=Sender.VOLTWAY, text=text, sent_at=now(), delivered=False
        )
        message_id = connection.execute(written.returning(messages.c.id)).scalar_one()
        outgoing[message_id] = SupplierMessage(
            thread_id=thread_id, supplier_id=invitation.supplier_id, text=text, rfq=rfq
        )
    return outgoing


def deliver_all(engine: Engine, outgoing: dict[int, SupplierMessage]) -> None:
    """Deliver messages that are already committed. One that fails stays marked not delivered."""
    for message_id, message in outgoing.items():
        try:
            deliver_message(message)
        except Unreachable as error:
            log.warning("Message %s was not delivered: %r", message_id, error.__cause__)
        else:
            with engine.begin() as connection:
                _mark_delivered(connection, messages.c.id == message_id)


@router.post(
    "/messages/{message_id}/resend",
    operation_id="resend_message",
    status_code=status.HTTP_204_NO_CONTENT,
)
def resend_message(message_id: int, email: SignedInEmail, engine: AppEngine) -> None:
    """Deliver a message again to a supplier that hasn't answered it."""
    # Two short transactions, so that no connection is held while the supplier is reached
    with engine.begin() as connection:
        message = _message_to_resend(connection, get_signed_in_user(email, connection), message_id)
    try:
        deliver_message(message)
    except Unreachable as error:
        reason = "The supplier can't be reached right now."
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, reason) from error
    with engine.begin() as connection:
        _mark_delivered(connection, messages.c.id == message_id)


def _message_to_resend(connection: Connection, user: User, message_id: int) -> SupplierMessage:
    """Return a message to deliver again, or refuse."""
    query = (
        select(messages.c.text, threads)
        .join(threads)
        .where(messages.c.id == message_id, messages.c.sender == Sender.VOLTWAY)
    )
    sent = connection.execute(query).one_or_none()
    event = find_event(connection, sent.event_id) if sent else None
    if sent is None or event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such message.")
    require_manager(user, event.category)
    refuse_blocked(connection, sent.supplier_id)
    if sent.status != ThreadStatus.WAITING_FOR_SUPPLIER:
        raise HTTPException(status.HTTP_409_CONFLICT, "The supplier has already answered.")
    return SupplierMessage(
        thread_id=sent.id,
        supplier_id=sent.supplier_id,
        text=sent.text,
        rfq=rfq_for_suppliers(event.rfq),
    )


async def signed_reply(
    request: Request, signature: Annotated[str, Header(alias=SIGNATURE_HEADER)] = ""
) -> Reply:
    """Return the request's reply, read only once its signature is checked."""
    body = await request.body()
    if not is_signed(body, signature):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The signature is not valid.")
    try:
        return Reply.model_validate_json(body)
    except ValidationError as error:
        reason = "This is not a supplier's reply."
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, reason) from error


@router.post(
    "/webhooks/supplier", operation_id="receive_reply", status_code=status.HTTP_204_NO_CONTENT
)
def receive_reply(reply: Annotated[Reply, Depends(signed_reply)], database: Database) -> None:
    """Record a supplier's reply, once."""
    answered = (
        update(threads)
        .where(
            threads.c.id == reply.thread_id,
            threads.c.status == ThreadStatus.WAITING_FOR_SUPPLIER,
        )
        .values(status=ThreadStatus.QUOTED)
    )
    if database.execute(answered).rowcount == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This thread isn't waiting for a reply.")
    # An answer proves that the message arrived, even if the supplier's receipt for it was lost
    _mark_delivered(database, messages.c.thread_id == reply.thread_id)
    database.execute(
        insert(messages).values(
            thread_id=reply.thread_id,
            sender=Sender.SUPPLIER,
            text=reply.text,
            sent_at=now(),
            delivered=True,
            **offer_columns(reply.offer),
        )
    )


def _mark_delivered(connection: Connection, which: ColumnElement[bool]) -> None:
    """Record that messages reached the supplier."""
    connection.execute(update(messages).where(which).values(delivered=True))
