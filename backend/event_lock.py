"""Lets changes to one event happen one at a time."""

from sqlalchemy import Connection, select

from backend.tables import events


def lock_event(connection: Connection, event_id: str) -> None:
    """Hold an event until the transaction ends."""
    connection.execute(select(events.c.id).where(events.c.id == event_id).with_for_update())
