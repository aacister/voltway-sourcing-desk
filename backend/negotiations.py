"""What the category manager can do about a negotiation: try it again, or leave it out."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Connection, select, update

from backend.dependencies import NEEDS_SIGN_IN, Database, SignedIn, require_manager
from backend.event_clock import settle_clock
from backend.statuses import ThreadStatus
from backend.suppliers import refuse_blocked
from backend.tables import events, threads
from backend.users import User
from backend.written import Written

# A negotiation that could still go on
UNFINISHED = (
    ThreadStatus.WAITING_FOR_SUPPLIER,
    ThreadStatus.NEGOTIATING,
    ThreadStatus.NEEDS_MANAGER,
)

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class Reason(BaseModel):
    """Why the category manager does something."""

    reason: Written


@router.post(
    "/threads/{thread_id}/try-again",
    operation_id="try_again",
    status_code=status.HTTP_204_NO_CONTENT,
)
def try_again(thread_id: int, user: SignedIn, database: Database) -> None:
    """Let a negotiation that stopped carry on. Only the category's manager may."""
    refuse_blocked(database, _hold_thread(database, user, thread_id))
    handed_over = (
        update(threads)
        .where(threads.c.id == thread_id, threads.c.status == ThreadStatus.NEEDS_MANAGER)
        .values(status=ThreadStatus.NEGOTIATING, asked_at=None)
    )
    if database.execute(handed_over).rowcount == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This negotiation hasn't stopped.")


@router.post(
    "/threads/{thread_id}/leave-out",
    operation_id="leave_out",
    status_code=status.HTTP_204_NO_CONTENT,
)
def leave_out(thread_id: int, why: Reason, user: SignedIn, database: Database) -> None:
    """Finish an event without one of its suppliers. Only the category's manager may."""
    _hold_thread(database, user, thread_id)
    left_out = (
        update(threads)
        .where(threads.c.id == thread_id, threads.c.status.in_(UNFINISHED))
        .values(status=ThreadStatus.LEFT_OUT, left_out_reason=why.reason)
    )
    if database.execute(left_out).rowcount == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This negotiation has already ended.")


def _hold_thread(connection: Connection, user: User, thread_id: int) -> str:
    """Hold a thread's event for its category's manager, and return the thread's supplier."""
    query = select(threads.c.supplier_id, threads.c.event_id, events.c.category).join(events)
    thread = connection.execute(query.where(threads.c.id == thread_id)).one_or_none()
    if thread is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such thread.")
    require_manager(user, thread.category)
    settle_clock(connection, thread.event_id)
    return thread.supplier_id
