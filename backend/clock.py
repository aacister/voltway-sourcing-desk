"""The time, read only here: real time, and an event's simulated time."""

from datetime import UTC, datetime
from enum import IntEnum
from typing import NamedTuple


class Speed(IntEnum):
    """How many times faster than real time an event waits for its suppliers."""

    REAL_TIME = 1
    A_WEEK_IN_15_SECONDS = 40320


class SavedClock(NamedTuple):
    """An event's time as last saved. One that has no real time stands still."""

    time: datetime
    saved_at: datetime | None
    speed: int


def now() -> datetime:
    """Return the current real time in UTC."""
    return datetime.now(UTC)


def simulated_time(clock: SavedClock, real_time: datetime, next_due: datetime | None) -> datetime:
    """Return an event's time: at its speed until the next reply is due, else at real speed."""
    if clock.saved_at is None:
        return clock.time
    elapsed = real_time - clock.saved_at
    if next_due is None or next_due <= clock.time:
        return clock.time + elapsed
    until_due = (next_due - clock.time) / clock.speed
    if elapsed < until_due:
        return clock.time + elapsed * clock.speed
    return next_due + (elapsed - until_due)
