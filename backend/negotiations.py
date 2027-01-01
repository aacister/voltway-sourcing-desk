"""Trying again a negotiation that stopped."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select, update

from backend.dependencies import NEEDS_SIGN_IN, Database, SignedIn, require_manager
from backend.event_clock import settle_clock
from backend.statuses import ThreadStatus
from backend.suppliers import refuse_blocked
from backend.tables import events, threads

router = APIRouter(dependencies=[NEEDS_SIGN_IN])


@router.post(
    "/threads/{thread_id}/try-again",
    operation_id="try_again",
    status_code=status.HTTP_204_NO_CONTENT,
)
def try_again(thread_id: int, user: SignedIn, database: Database) -> None:
    """Let a negotiation that stopped carry on. Only the category's manager may."""
    query = select(threads.c.supplier_id, threads.c.event_id, events.c.category).join(events)
    thread = database.execute(query.where(threads.c.id == thread_id)).one_or_none()
    if thread is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such thread.")
    require_manager(user, thread.category)
    refuse_blocked(database, thread.supplier_id)
    settle_clock(database, thread.event_id)
    handed_over = (
        update(threads)
        .where(threads.c.id == thread_id, threads.c.status == ThreadStatus.NEEDS_MANAGER)
        .values(status=ThreadStatus.NEGOTIATING, asked_at=None)
    )
    if database.execute(handed_over).rowcount == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This negotiation hasn't stopped.")
