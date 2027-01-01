"""Where an event stands once it has an RFQ that nobody has approved."""

from datetime import UTC, date, datetime, time
from typing import Any
from uuid import uuid4

from backend.clock import Speed
from backend.statuses import EventStatus

OPENING_TIME = time(9, tzinfo=UTC)


def waiting_for_approval(opens_on: date) -> dict[str, Any]:
    """Return an event's columns, its clock still on the morning it opens."""
    return {
        "status": EventStatus.WAITING_FOR_RFQ_APPROVAL,
        "run_id": str(uuid4()),
        "turn": 0,
        "is_stopped": False,
        "clock_time": datetime.combine(opens_on, OPENING_TIME),
        "clock_speed": Speed.A_WEEK_IN_15_SECONDS,
    }
