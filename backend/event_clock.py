"""Each event's own clock, kept in the database."""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Connection, exists, func, or_, select, update

from backend.clock import SavedClock, Speed, now, simulated_time
from backend.event_lock import lock_event
from backend.statuses import ThreadStatus
from backend.tables import events, messages, threads
from backend.thread_records import ON_ITS_WAY, UNANSWERED


class EventClock(BaseModel):
    """An event's time, and the speed at which it waits."""

    time: datetime
    speed: Speed


def read_clock(connection: Connection, event_id: str) -> EventClock:
    """Return an event's time now."""
    return _clock_at(connection, event_id, now())


def start_clock(connection: Connection, event_id: str) -> datetime:
    """Start an event's clock, and return its time."""
    start = update(events).where(events.c.id == event_id).values(clock_saved_at=now())
    return connection.execute(start.returning(events.c.clock_time)).scalar_one()


def settle_clock(connection: Connection, event_id: str) -> datetime:
    """Save an event's time before anything that its clock depends on changes, and return it.

    Holds the event until the transaction ends, so that such changes happen one at a time.
    """
    lock_event(connection, event_id)
    real_time = now()  # Read once, so that no time is lost between working it out and saving it
    time = _clock_at(connection, event_id, real_time).time
    is_running = (events.c.id == event_id, events.c.clock_saved_at.is_not(None))
    saved = {"clock_time": time, "clock_saved_at": real_time}
    connection.execute(update(events).where(*is_running).values(saved))
    return time


def set_speed(connection: Connection, event_id: str, speed: Speed) -> None:
    """Change an event's speed from now on."""
    settle_clock(connection, event_id)
    connection.execute(update(events).where(events.c.id == event_id).values(clock_speed=speed))


def _clock_at(connection: Connection, event_id: str, real_time: datetime) -> EventClock:
    """Return an event's clock at a real time.

    While a negotiator has a turn to take, or a message of ours is still being delivered, nothing
    is waited for. Otherwise that time would pass at the event's speed, and use up suppliers' days.
    """
    on_event = select(messages.c.id).join(threads).where(threads.c.event_id == event_id)
    is_thinking = exists().where(
        threads.c.event_id == event_id, threads.c.status == ThreadStatus.NEGOTIATING
    )
    is_delivering = on_event.where(UNANSWERED).exists()
    next_due = on_event.with_only_columns(func.min(messages.c.sent_at)).where(ON_ITS_WAY)
    # One query, so that a reply recorded meanwhile can't be paired with an older saved time
    query = select(
        events.c.clock_time,
        events.c.clock_saved_at,
        events.c.clock_speed,
        next_due.scalar_subquery(),
        or_(is_thinking, is_delivering),
    )
    *saved, due, is_busy = connection.execute(query.where(events.c.id == event_id)).one()
    clock = SavedClock(*saved)
    time = simulated_time(clock, real_time, None if is_busy else due)
    return EventClock(time=time, speed=Speed(clock.speed))
