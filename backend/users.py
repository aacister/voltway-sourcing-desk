"""Voltway's users."""

from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.tables import users

CATEGORY_MANAGER = "category_manager"
DIRECTOR = "procurement_director"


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

    def oversees(self, category: str) -> bool:
        """Return whether the user may award or end the category's events (POL-1.2)."""
        return self.role == DIRECTOR or self.manages(category)

    def may_spend(self, price: Decimal) -> bool:
        """Return whether an award's total price is within the user's limit (POL-1.3)."""
        return self.approval_limit_usd is None or price <= self.approval_limit_usd


def find_user(connection: Connection, email: str) -> User | None:
    """Return the user with an email address, or None."""
    row = connection.execute(select(users).where(users.c.email == email)).mappings().one_or_none()
    return User.model_validate(row) if row else None
