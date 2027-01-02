"""A stand-in for real time, which passes only when a test says so."""

from datetime import UTC, datetime, timedelta

import pytest

READERS = (
    "event_clock",
    "threads",
    "delivery",
    "moves",
    "turns",
    "planning",
    "submissions",
    "evaluations",
    "evaluation_events",
    "evaluation_steps",
)


class RealTime:
    """The real time that the backend reads."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Take the place of the real clock."""
        self.time = datetime(2026, 12, 31, 12, tzinfo=UTC)
        self.each_reading_takes = timedelta(0)
        for module in READERS:
            monkeypatch.setattr(f"backend.{module}.now", self._read)

    def _read(self) -> datetime:
        """Return the time, after however long it takes to read."""
        self.time += self.each_reading_takes
        return self.time

    def pass_by(self, **duration: float) -> None:
        """Let some time go by."""
        self.time += timedelta(**duration)
