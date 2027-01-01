"""The scout's shortlist for an event, as people read it."""

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.tables import shortlist_entries, suppliers


class ShortlistEntry(BaseModel):
    """A supplier that qualified, and why the scout chose it or left it out."""

    supplier_id: str
    supplier_name: str
    is_chosen: bool
    reason: str


def shortlist_of(connection: Connection, event_id: str) -> list[ShortlistEntry]:
    """Return an event's shortlist, those chosen first."""
    query = (
        select(shortlist_entries, suppliers.c.name.label("supplier_name"))
        .join(suppliers)
        .where(shortlist_entries.c.event_id == event_id)
        .order_by(shortlist_entries.c.is_chosen.desc(), suppliers.c.name)
    )
    return [ShortlistEntry.model_validate(row) for row in connection.execute(query).mappings()]
