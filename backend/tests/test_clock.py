"""Tests of the clock."""

from datetime import timedelta

from backend import clock


def test_now_is_in_utc() -> None:
    assert clock.now().utcoffset() == timedelta(0)
