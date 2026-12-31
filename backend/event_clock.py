"""Each event's own clock, kept in the database."""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Connection, func, select, update

from backend.clock import SavedClock, Speed, now, simulated_time
from backend.tables import events, messages, threads
from backend.thread_records import ON_ITS_WAY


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
    this_event = events.c.id == event_id
    held = select(events.c.clock_saved_at).where(this_event).with_for_update()
    is_running = connection.execute(held).scalar_one() is not None
    real_time = now()  # Read once, so that no time is lost between working it out and saving it
    time = _clock_at(connection, event_id, real_time).time
    if is_running:
        saved = update(events).where(this_event).values(clock_time=time, clock_saved_at=real_time)
        connection.execute(saved)
    return time


def set_speed(connection: Connection, event_id: str, speed: Speed) -> None:
    """Change an event's speed from now on."""
    settle_clock(connection, event_id)
    connection.execute(update(events).where(events.c.id == event_id).values(clock_speed=speed))


def _clock_at(connection: Connection, event_id: str, real_time: datetime) -> EventClock:
    """Return an event's clock at a real time."""
    next_due = (
        select(func.min(messages.c.sent_at))
        .join(threads)
        .where(threads.c.event_id == event_id, ON_ITS_WAY)
        .scalar_subquery()
    )
    # One query, so that a reply recorded meanwhile can't be paired with an older saved time
    query = select(events.c.clock_time, events.c.clock_saved_at, events.c.clock_speed, next_due)
    *saved, due = connection.execute(query.where(events.c.id == event_id)).one()
    clock = SavedClock(*saved)
    return EventClock(time=simulated_time(clock, real_time, due), speed=Speed(clock.speed))
