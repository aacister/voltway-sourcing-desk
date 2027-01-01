"""What the category manager can do about a negotiation: try it again, or leave it out."""

from datetime import datetime
from typing import NamedTuple

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import Connection, select, update

from backend.comparisons import compare_when_over
from backend.dependencies import NEEDS_SIGN_IN, Database, SignedIn, require_manager
from backend.event_clock import settle_clock
from backend.statuses import UNFINISHED, ThreadStatus
from backend.suppliers import refuse_blocked
from backend.tables import events, threads
from backend.users import User
from backend.written import Reason

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


class Held(NamedTuple):
    """A thread that nothing else can change until the request is done."""

    event_id: str
    supplier_id: str
    time: datetime  # By the event's clock


@router.post(
    "/threads/{thread_id}/try-again",
    operation_id="try_again",
    status_code=status.HTTP_204_NO_CONTENT,
)
def try_again(thread_id: int, user: SignedIn, database: Database) -> None:
    """Let a negotiation that stopped carry on. Only the category's manager may."""
    refuse_blocked(database, _hold_thread(database, user, thread_id).supplier_id)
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
    thread = _hold_thread(database, user, thread_id)
    left_out = (
        update(threads)
        .where(threads.c.id == thread_id, threads.c.status.in_(UNFINISHED))
        .values(
            status=ThreadStatus.LEFT_OUT,
            left_out_reason=why.reason,
            left_out_by=user.id,
            left_out_at=thread.time,
        )
    )
    if database.execute(left_out).rowcount == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This negotiation has already ended.")
    compare_when_over(database, thread.event_id)


def _hold_thread(connection: Connection, user: User, thread_id: int) -> Held:
    """Hold a thread's event for its category's manager, and return the thread."""
    query = select(threads.c.supplier_id, threads.c.event_id, events.c.category).join(events)
    thread = connection.execute(query.where(threads.c.id == thread_id)).one_or_none()
    if thread is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such thread.")
    require_manager(user, thread.category)
    time = settle_clock(connection, thread.event_id)
    return Held(thread.event_id, thread.supplier_id, time)
