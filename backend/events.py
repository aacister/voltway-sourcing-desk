"""Reading sourcing events, and changing how fast their clocks run."""

from fastapi import APIRouter, status
from pydantic import BaseModel

from backend.clock import Speed
from backend.dependencies import (
    NEEDS_SIGN_IN,
    Database,
    RequestedEvent,
    SignedIn,
    require_manager,
)
from backend.event_clock import set_speed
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


class ClockSpeed(BaseModel):
    """The speed to wait at."""

    speed: Speed


@router.post(
    "/events/{event_id}/clock-speed",
    operation_id="set_clock_speed",
    status_code=status.HTTP_204_NO_CONTENT,
)
def set_clock_speed(
    chosen: ClockSpeed, event: RequestedEvent, user: SignedIn, database: Database
) -> None:
    """Change how fast an event waits for its suppliers."""
    require_manager(user, event.category)
    set_speed(database, event.id, chosen.speed)
