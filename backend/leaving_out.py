"""Finishes an event without some of its suppliers."""

from datetime import datetime

from sqlalchemy import ColumnElement, Connection, update

from backend.statuses import UNFINISHED, ThreadStatus
from backend.tables import threads


def leave_out_where(
    connection: Connection,
    is_wanted: ColumnElement[bool],
    reason: str,
    user_id: str | None,
    time: datetime,
) -> int:
    """Leave out the negotiations wanted that haven't ended, and return how many that was."""
    left_out = (
        update(threads)
        .where(is_wanted, threads.c.status.in_(UNFINISHED))
        .values(
            status=ThreadStatus.LEFT_OUT,
            left_out_reason=reason,
            left_out_by=user_id,
            left_out_at=time,
        )
    )
    return connection.execute(left_out).rowcount
