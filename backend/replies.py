"""Suppliers' replies: received by webhook, then held until the event's clock reaches them."""

from datetime import datetime
from typing import Annotated, NamedTuple

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import AwareDatetime, BaseModel, ValidationError
from sqlalchemy import Connection, insert, select, update

from backend.comparisons import compare_when_over
from backend.delivery import mark_delivered
from backend.dependencies import Database
from backend.event_clock import read_clock, settle_clock
from backend.model_calls import Role, record_call
from backend.statuses import ThreadStatus
from backend.tables import messages, threads
from backend.thread_records import IS_AWAITED, Offer, Sender, offer_columns
from backend.webhook import SIGNATURE_HEADER, is_signed
from openrouter import ModelCall

router = APIRouter()


class Reply(BaseModel):
    """A supplier's reply to one round's message, with the simulated time it is due."""

    thread_id: int
    round: int
    due_at: AwareDatetime
    text: str
    offer: Offer | None  # None ends the negotiation
    calls: list[ModelCall] = []  # To the model that worded it


class Due(NamedTuple):
    """A reply whose time has come."""

    message_id: int
    thread_id: int
    has_offer: bool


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
def receive_reply(
    reply: Annotated[Reply, Depends(signed_reply)], database: Database, response: Response
) -> None:
    """Hold a supplier's reply until it is due, once for each round.

    What its wording cost is recorded even if nobody is waiting for it any more.
    """
    query = select(threads.c.event_id).where(threads.c.id == reply.thread_id)
    event_id = database.execute(query).scalar_one_or_none()
    if event_id is None:
        response.status_code = status.HTTP_409_CONFLICT
        return
    settle_clock(database, event_id)
    for call in reply.calls:
        record_call(database, call, Role.SUPPLIER, event_id, reply.thread_id)
    answered = _message_answered(database, reply)
    if answered is None:
        response.status_code = status.HTTP_409_CONFLICT
        return
    # An answer proves that the message arrived, even if the supplier's receipt for it was lost
    mark_delivered(database, answered)
    database.execute(
        insert(messages).values(
            thread_id=reply.thread_id,
            round=reply.round,
            sender=Sender.SUPPLIER,
            text=reply.text,
            sent_at=reply.due_at,
            delivered=False,
            **(offer_columns(reply.offer) if reply.offer else {}),
        )
    )


def events_with_replies(connection: Connection) -> list[str]:
    """Return the events that have replies on their way."""
    query = select(threads.c.event_id).join(messages).where(IS_AWAITED).distinct()
    return list(connection.execute(query).scalars())


def release_due(connection: Connection, event_id: str) -> None:
    """Let in each reply that the event's clock has reached.

    One with an offer makes it a negotiator's turn. One without means that the supplier has left.
    """
    if not _due(connection, event_id, read_clock(connection, event_id).time):
        return
    time = settle_clock(connection, event_id)
    due = _due(connection, event_id, time)
    for reply in due:
        mark_delivered(connection, reply.message_id)
        status = ThreadStatus.NEGOTIATING if reply.has_offer else ThreadStatus.WITHDRAWN
        moved_on = update(threads).where(threads.c.id == reply.thread_id)
        connection.execute(moved_on.values(status=status, asked_at=None))
    if not all(reply.has_offer for reply in due):
        compare_when_over(connection, event_id)


def _message_answered(connection: Connection, reply: Reply) -> int | None:
    """Return the message that a reply answers, or None for a reply to nothing or a second one."""
    in_its_round = (messages.c.thread_id == reply.thread_id, messages.c.round == reply.round)
    is_open = threads.c.status != ThreadStatus.LEFT_OUT
    query = select(messages.c.sender, messages.c.id).join(threads).where(*in_its_round, is_open)
    in_round = {sender: message_id for sender, message_id in connection.execute(query)}
    return None if Sender.SUPPLIER in in_round else in_round.get(Sender.VOLTWAY)


def _due(connection: Connection, event_id: str, time: datetime) -> list[Due]:
    """Return each reply due by a time."""
    has_offer = messages.c.offer_unit_price.is_not(None)
    query = select(messages.c.id, messages.c.thread_id, has_offer).join(threads)
    due = query.where(threads.c.event_id == event_id, IS_AWAITED, messages.c.sent_at <= time)
    return [Due(*row) for row in connection.execute(due)]
