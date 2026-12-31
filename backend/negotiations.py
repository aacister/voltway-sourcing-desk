"""Starting a negotiation with a supplier, and trying again one that stopped."""

from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import Connection, select, update
from sqlalchemy.exc import IntegrityError

from backend.dependencies import NEEDS_SIGN_IN, Database, SignedIn, require_manager
from backend.statuses import ThreadStatus
from backend.suppliers import refuse_blocked
from backend.tables import events, threads
from backend.users import User

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


@router.post(
    "/threads/{thread_id}/negotiation",
    operation_id="start_negotiation",
    status_code=status.HTTP_204_NO_CONTENT,
)
def start_negotiation(thread_id: int, user: SignedIn, database: Database) -> None:
    """Start a negotiation with a supplier that has quoted."""
    _check_manager(database, user, thread_id)
    started = {"negotiation_id": str(uuid4()), "started_by": user.id}
    _hand_over(database, thread_id, ThreadStatus.QUOTED, **started)


@router.post(
    "/threads/{thread_id}/try-again",
    operation_id="try_again",
    status_code=status.HTTP_204_NO_CONTENT,
)
def try_again(thread_id: int, user: SignedIn, database: Database) -> None:
    """Let a negotiation that stopped carry on."""
    _check_manager(database, user, thread_id)
    _hand_over(database, thread_id, ThreadStatus.NEEDS_MANAGER, stop_reason=None)


def _check_manager(connection: Connection, user: User, thread_id: int) -> None:
    """Refuse anyone but the category's manager, and a supplier that is blocked."""
    query = select(threads.c.supplier_id, events.c.category).join(events)
    thread = connection.execute(query.where(threads.c.id == thread_id)).one_or_none()
    if thread is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such thread.")
    require_manager(user, thread.category)
    refuse_blocked(connection, thread.supplier_id)


def _hand_over(
    connection: Connection, thread_id: int, expected: ThreadStatus, **changes: str | None
) -> None:
    """Make it the negotiator's turn, if the thread stands where it should."""
    handed_over = (
        update(threads)
        .where(threads.c.id == thread_id, threads.c.status == expected)
        .values(status=ThreadStatus.NEGOTIATING, asked_at=None, **changes)
    )
    try:
        is_ready = connection.execute(handed_over).rowcount == 1
    except IntegrityError as error:  # The database allows one running negotiation on an event
        reason = "A negotiation is already running on this event."
        raise HTTPException(status.HTTP_409_CONFLICT, reason) from error
    if not is_ready:
        raise HTTPException(status.HTTP_409_CONFLICT, "This supplier isn't ready for that.")
