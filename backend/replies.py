"""Suppliers' replies: received by webhook, then held until the event's clock reaches them."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import AwareDatetime, BaseModel, ValidationError
from sqlalchemy import Connection, insert, select, update

from backend.delivery import mark_delivered
from backend.dependencies import Database
from backend.event_clock import read_clock, settle_clock
from backend.statuses import ThreadStatus
from backend.tables import messages, threads
from backend.thread_records import IS_AWAITED, Offer, Sender, offer_columns
from backend.webhook import SIGNATURE_HEADER, is_signed

router = APIRouter()


class Reply(BaseModel):
    """A supplier's reply to one round's message, with the simulated time it is due."""

    thread_id: int
    round: int
    due_at: AwareDatetime
    text: str
    offer: Offer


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
    """Hold a supplier's reply until it is due, once for each round."""
    query = select(threads.c.event_id).where(threads.c.id == reply.thread_id)
    event_id = database.execute(query).scalar_one_or_none()
    if event_id is None:
        raise _not_waiting()
    settle_clock(database, event_id)
    # An answer proves that the message arrived, even if the supplier's receipt for it was lost
    mark_delivered(database, _message_answered(database, reply))
    database.execute(
        insert(messages).values(
            thread_id=reply.thread_id,
            round=reply.round,
            sender=Sender.SUPPLIER,
            text=reply.text,
            sent_at=reply.due_at,
            delivered=False,
            **offer_columns(reply.offer),
        )
    )


def events_with_replies(connection: Connection) -> list[str]:
    """Return the events that have replies on their way."""
    query = select(threads.c.event_id).join(messages).where(IS_AWAITED).distinct()
    return list(connection.execute(query).scalars())


def release_due(connection: Connection, event_id: str) -> None:
    """Let in each reply that the event's clock has reached, which makes it a negotiator's turn."""
    if not _due(connection, event_id, read_clock(connection, event_id).time):
        return
    time = settle_clock(connection, event_id)
    for message_id, thread_id in _due(connection, event_id, time):
        mark_delivered(connection, message_id)
        its_turn = {"status": ThreadStatus.NEGOTIATING, "asked_at": None}
        connection.execute(update(threads).where(threads.c.id == thread_id).values(its_turn))


def _message_answered(connection: Connection, reply: Reply) -> int:
    """Return the message that a reply answers. Refuse a reply to nothing, or a second one."""
    in_its_round = (messages.c.thread_id == reply.thread_id, messages.c.round == reply.round)
    is_open = threads.c.status != ThreadStatus.LEFT_OUT
    query = select(messages.c.sender, messages.c.id).join(threads).where(*in_its_round, is_open)
    in_round = {sender: message_id for sender, message_id in connection.execute(query)}
    if Sender.VOLTWAY not in in_round or Sender.SUPPLIER in in_round:
        raise _not_waiting()
    return in_round[Sender.VOLTWAY]


def _due(connection: Connection, event_id: str, time: datetime) -> list[tuple[int, int]]:
    """Return the message and thread of each reply due by a time."""
    query = select(messages.c.id, messages.c.thread_id).join(threads)
    due = query.where(threads.c.event_id == event_id, IS_AWAITED, messages.c.sent_at <= time)
    return [(message_id, thread_id) for message_id, thread_id in connection.execute(due)]


def _not_waiting() -> HTTPException:
    """Return the answer to a reply that no message is waiting for."""
    return HTTPException(status.HTTP_409_CONFLICT, "This thread isn't waiting for a reply.")
