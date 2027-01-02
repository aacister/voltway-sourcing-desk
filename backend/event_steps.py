"""Moves an event from one step to the next, once, and hands the agents their turns."""

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, Connection, insert, update

from backend.event_clock import settle_clock
from backend.leaving_out import leave_out_where
from backend.review_steps import close_review
from backend.statuses import EventStatus
from backend.tables import events, stops, threads

# The steps at which the agents work on the whole event
AGENTS_STEPS = (EventStatus.PLANNING, EventStatus.SHORTLISTING, EventStatus.ANALYZING)


def move_on(connection: Connection, event_id: str, at: EventStatus, to: EventStatus) -> None:
    """Move an event on from a step, which only the first to ask can do."""
    _change(connection, event_id, {"status": to}, events.c.status == at)


def give_agents_turn(
    connection: Connection, event_id: str, at: EventStatus, to: EventStatus
) -> None:
    """Move an event on to a step at which the agents work, which makes it a new turn."""
    new_turn = {"status": to, "turn": events.c.turn + 1, "asked_at": None}
    _change(connection, event_id, new_turn, events.c.status == at)


def stop_work(connection: Connection, event_id: str, turn: int, reason: str) -> None:
    """Stop the agents' turn until the category manager tries again, unless it is over."""
    time = settle_clock(connection, event_id)
    still_on = (
        events.c.id == event_id,
        events.c.turn == turn,
        events.c.status.in_(AGENTS_STEPS),
        events.c.is_stopped.is_(False),
    )
    if connection.execute(update(events).where(*still_on).values(is_stopped=True)).rowcount == 1:
        record = {"event_id": event_id, "reason": reason, "stopped_at": time}
        connection.execute(insert(stops).values(record))


def try_work_again(connection: Connection, event_id: str) -> None:
    """Let work that stopped start afresh, as a new turn."""
    afresh = {"is_stopped": False, "turn": events.c.turn + 1, "asked_at": None}
    _change(connection, event_id, afresh, events.c.is_stopped.is_(True))


def end_without_award(connection: Connection, event_id: str, user_id: str, reason: str) -> None:
    """End an event at any step but its last, with everything still running on it."""
    time = settle_clock(connection, event_id)
    ended = {
        "status": EventStatus.ENDED,
        "is_stopped": False,
        "end_reason": reason,
        "ended_by": user_id,
        "ended_at": time,
    }
    is_open = events.c.status.not_in((EventStatus.DONE, EventStatus.ENDED))
    _change(connection, event_id, ended, is_open)
    on_event = threads.c.event_id == event_id
    leave_out_where(connection, on_event, "The event was ended.", user_id, time)
    close_review(connection, event_id)


def _change(
    connection: Connection, event_id: str, values: dict[str, Any], at: ColumnElement[bool]
) -> None:
    """Change an event that still stands where the caller saw it, or refuse."""
    settle_clock(connection, event_id)
    changed = update(events).where(events.c.id == event_id, at).values(values)
    if connection.execute(changed).rowcount == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This event has already moved on.")
