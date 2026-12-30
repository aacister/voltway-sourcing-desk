"""Voltway's users."""

from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.tables import users

CATEGORY_MANAGER = "category_manager"


class User(BaseModel):
    """A category manager or the procurement director."""

    id: str
    name: str
    email: str
    role: str
    categories: list[str]
    approval_limit_usd: Decimal | None

    def manages(self, category: str) -> bool:
        """Return whether the user is the category's manager. The director is not (POL-2.2)."""
        return self.role == CATEGORY_MANAGER and category in self.categories


def find_user(connection: Connection, email: str) -> User | None:
    """Return the user with an email address, or None."""
    row = connection.execute(select(users).where(users.c.email == email)).mappings().one_or_none()
    return User.model_validate(row) if row else None
