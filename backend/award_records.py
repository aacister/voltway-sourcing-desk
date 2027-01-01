"""How an event finished, as people read it: with an award, or ended without one."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Connection, RowMapping, select

from backend.tables import awards, suppliers, threads, users


class Award(BaseModel):
    """Who got the order, and who approved it. Its offer and cost are in the comparison."""

    supplier_id: str
    supplier_name: str
    reason: str | None
    sole_source_reason: str | None
    approved_by: str
    approved_at: datetime


class Ending(BaseModel):
    """Why an event ended without an award."""

    reason: str
    ended_by: str
    ended_at: datetime


def award_on(connection: Connection, event_id: str) -> Award | None:
    """Return an event's award, or None without one."""
    query = (
        select(
            awards.c.reason,
            awards.c.sole_source_reason,
            awards.c.approved_at,
            threads.c.supplier_id,
            suppliers.c.name.label("supplier_name"),
            users.c.name.label("approved_by"),
        )
        .join_from(awards, threads)
        .join(suppliers)
        .join(users, users.c.id == awards.c.approved_by)
        .where(awards.c.event_id == event_id)
    )
    row = connection.execute(query).mappings().one_or_none()
    return Award.model_validate(row) if row else None


def ending_of(connection: Connection, event: RowMapping | dict[str, Any]) -> Ending | None:
    """Return why an event ended, or None if it hasn't."""
    if event["end_reason"] is None:
        return None
    ended_by = connection.execute(select(users.c.name).where(users.c.id == event["ended_by"]))
    return Ending(
        reason=event["end_reason"], ended_by=ended_by.scalar_one(), ended_at=event["ended_at"]
    )
