"""Tells Voltway's real events from an evaluation's copies, which people never act on."""

from sqlalchemy import Column, ColumnElement, exists, select

from backend.statuses import TestSet
from backend.tables import evaluation_events, evaluations, events

IS_REAL = ~exists().where(evaluation_events.c.event_id == events.c.id)


def may_trace(event_id: Column[str]) -> ColumnElement[bool]:
    """Say whether work on an event may be traced, where people can read its messages."""
    copied = select(evaluation_events.c.event_id).join(evaluations)
    return event_id.not_in(copied.where(evaluations.c.set == TestSet.HELD_OUT))
