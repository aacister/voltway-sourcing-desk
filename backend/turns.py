"""Asks the agents to take each negotiation's turn, again until they have moved."""

import logging
from datetime import timedelta

from sqlalchemy import Connection, or_, update

from backend.agent_service import resume_thread
from backend.clock import now
from backend.runtime_calls import Unreachable
from backend.statuses import ThreadStatus
from backend.tables import threads

ASK_AGAIN_AFTER = timedelta(seconds=10)  # Real time

log = logging.getLogger(__name__)


def claim_turns(connection: Connection) -> list[str]:
    """Return the negotiations to ask the agents about, each marked as asked."""
    is_due = or_(threads.c.asked_at.is_(None), threads.c.asked_at < now() - ASK_AGAIN_AFTER)
    claim = (
        update(threads)
        .where(threads.c.status == ThreadStatus.NEGOTIATING, is_due)
        .values(asked_at=now())
    )
    return list(connection.execute(claim.returning(threads.c.negotiation_id)).scalars())


def ask_agents(negotiation_ids: list[str]) -> None:
    """Ask the agents to carry on. If they can't be reached, they are asked again later."""
    for negotiation_id in negotiation_ids:
        try:
            resume_thread(negotiation_id)
        except Unreachable as error:
            log.warning("The agents were not reached: %r", error.__cause__)
            return
