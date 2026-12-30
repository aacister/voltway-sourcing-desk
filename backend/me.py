"""The signed-in user's own details."""

from fastapi import APIRouter

from backend.dependencies import SignedIn
from backend.users import User

router = APIRouter()


@router.get("/me", operation_id="get_me")
def get_me(user: SignedIn) -> User:
    """Return the signed-in user."""
    return user
