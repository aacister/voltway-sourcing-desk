"""Tests of working out an event's time."""

from datetime import UTC, datetime, timedelta

import pytest

from backend import clock
from backend.clock import SavedClock, Speed, simulated_time

FAST = Speed.A_WEEK_IN_15_SECONDS
OPENS = datetime(2027, 1, 11, 9, tzinfo=UTC)
SAVED_AT = datetime(2026, 12, 31, 12, tzinfo=UTC)
DUE = OPENS + timedelta(days=3.5)  # Seven and a half seconds away at the fast speed


def test_now_is_in_utc() -> None:
    assert clock.now().utcoffset() == timedelta(0)


def _time_after(seconds: float, speed: Speed = FAST, due: datetime | None = DUE) -> datetime:
    """Return the event's time some real seconds after its clock was saved."""
    clock = SavedClock(OPENS, SAVED_AT, speed)
    return simulated_time(clock, SAVED_AT + timedelta(seconds=seconds), due)


def test_a_clock_that_has_not_started_stands_still() -> None:
    clock = SavedClock(OPENS, None, FAST)
    assert simulated_time(clock, SAVED_AT + timedelta(days=30), None) == OPENS


def test_a_week_passes_in_15_seconds_while_waiting() -> None:
    assert _time_after(15, due=OPENS + timedelta(days=30)) == OPENS + timedelta(days=7)


@pytest.mark.parametrize("due", [None, OPENS, OPENS - timedelta(days=1)])
def test_real_speed_applies_with_nothing_to_wait_for(due: datetime | None) -> None:
    assert _time_after(30, due=due) == OPENS + timedelta(seconds=30)


def test_real_speed_applies_again_once_a_reply_is_due() -> None:
    assert _time_after(7.5) == DUE
    assert _time_after(7.5 + 3600) == DUE + timedelta(hours=1)


def test_real_time_is_the_same_with_or_without_a_reply_to_wait_for() -> None:
    days = 5 * 24 * 3600
    for due in (DUE, None):
        assert _time_after(days, Speed.REAL_TIME, due) == OPENS + timedelta(days=5)
