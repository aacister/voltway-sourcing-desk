"""The ids of new events, which are alike whoever starts them."""

from uuid import uuid4


def new_event_id() -> str:
    """Return an id for a new event."""
    return f"evt-{uuid4().hex[:8]}"
