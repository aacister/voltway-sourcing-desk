"""What the routers share: the database, the signed-in user and the requested event."""

from collections.abc import Iterator
from functools import cache
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Connection, Engine

from backend.auth import InvalidSignIn, signed_in_email
from backend.database import MAX_CONNECTIONS, create_database, database_url
from backend.event_records import Event, PlannedEvent, find_event
from backend.real_events import IS_REAL
from backend.users import User, find_user


@cache
def get_engine() -> Engine:
    """Return the app's one engine."""
    return create_database(database_url())


AppEngine = Annotated[Engine, Depends(get_engine)]


def get_connection(engine: AppEngine) -> Iterator[Connection]:
    """Give a request one transaction, committed before its response is sent."""
    with engine.begin() as connection:
        yield connection


# Requests over the pool's size wait here. Waiting in the pool would hold a worker thread each,
# leaving none for the requests that have a connection to finish on.
Database = Annotated[
    Connection, Depends(get_connection, scope="function", max_concurrency=MAX_CONNECTIONS)
]


def _refused() -> HTTPException:
    """Return the one answer to every bad sign-in."""
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in.")


def get_signed_in_email(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
) -> str:
    """Return the email address in the request's access token, checked without the database."""
    try:
        return signed_in_email(credentials.credentials)
    except InvalidSignIn as error:
        raise _refused() from error


SignedInEmail = Annotated[str, Depends(get_signed_in_email)]


def get_signed_in_user(email: SignedInEmail, database: Database) -> User:
    """Return the user who made the request."""
    user = find_user(database, email)
    if user is None:
        raise _refused()
    return user


NEEDS_SIGN_IN = Depends(get_signed_in_user, scope="function")
SignedIn = Annotated[User, NEEDS_SIGN_IN]


def require_manager(user: User, category: str) -> None:
    """Refuse anyone but the category's manager."""
    if not user.manages(category):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the category's manager may do this.")


def require_overseer(user: User, category: str) -> None:
    """Refuse anyone but the category's manager and the procurement director (POL-1.2)."""
    if not user.oversees(category):
        reason = "Only the category's manager or the procurement director may do this."
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)


def get_requested_event(event_id: str, database: Database) -> Event:
    """Return the real event named in the request's path."""
    event = find_event(database, event_id, Event, IS_REAL)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such event.")
    return event


RequestedEvent = Annotated[Event, Depends(get_requested_event, scope="function")]


def as_planned(event: Event) -> PlannedEvent:
    """Return an event that must have its RFQ by now."""
    if event.rfq is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This event has no RFQ yet.")
    return PlannedEvent.model_validate(dict(event))


def get_requested_planned_event(event: RequestedEvent) -> PlannedEvent:
    """Return the event named in the request's path, once it has an RFQ."""
    return as_planned(event)


RequestedPlannedEvent = Annotated[
    PlannedEvent, Depends(get_requested_planned_event, scope="function")
]
