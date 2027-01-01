"""Sections of the procurement policy and the spec library, by the id that cites them."""

from pydantic import BaseModel
from sqlalchemy import Connection, or_, select

from backend.tables import sections


class Section(BaseModel):
    """A section, whole."""

    id: str
    title: str
    text: str


class Citation(BaseModel):
    """A section that was relied on."""

    id: str
    title: str


def sections_under(connection: Connection, *prefixes: str) -> list[Section]:
    """Return the sections whose ids start with any of the prefixes, in order."""
    wanted = or_(*(sections.c.id.startswith(prefix) for prefix in prefixes))
    query = select(sections).where(wanted).order_by(sections.c.id)
    return [Section.model_validate(row) for row in connection.execute(query).mappings()]


def cited(connection: Connection, ids: list[str]) -> list[Citation]:
    """Return the sections with the ids given, leaving out any that don't exist."""
    query = select(sections).where(sections.c.id.in_(ids)).order_by(sections.c.id)
    return [Citation.model_validate(row) for row in connection.execute(query).mappings()]
