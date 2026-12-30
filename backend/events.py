"""Reading sourcing events."""

from fastapi import APIRouter

from backend.dependencies import NEEDS_SIGN_IN, Database, RequestedEvent
from backend.event_records import Event, EventSummary, all_events

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


@router.get("/events", operation_id="list_events")
def list_events(database: Database) -> list[EventSummary]:
    """List every event, in the order they open."""
    return all_events(database)


@router.get("/events/{event_id}", operation_id="get_event")
def get_event(event: RequestedEvent) -> Event:
    """Return an event in full."""
    return event
