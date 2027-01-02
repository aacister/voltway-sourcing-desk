"""Asks the agents to take each of their turns, again until they have moved."""

import logging
from collections.abc import Callable
from datetime import timedelta
from typing import NamedTuple

from sqlalchemy import Column, ColumnElement, Connection, Table, or_, select, update

from backend.agent_service import resume_event, resume_review, resume_thread
from backend.baseline import is_baselines
from backend.clock import now
from backend.event_steps import AGENTS_STEPS
from backend.runtime_calls import Unreachable
from backend.statuses import ReviewStatus, ThreadStatus
from backend.tables import events, reviews, threads

ASK_AGAIN_AFTER = timedelta(seconds=10)  # Real time

log = logging.getLogger(__name__)


class Turn(NamedTuple):
    """A turn to ask the agents to take, and the operation that asks for it."""

    ask: Callable[[str], None]
    id: str


def claim_turns(connection: Connection) -> list[Turn]:
    """Return the turns to ask the agents to take, each marked as asked."""
    at_work = (
        events.c.status.in_(AGENTS_STEPS),
        events.c.is_stopped.is_(False),
        ~is_baselines(events.c.id),
    )
    negotiating = (
        threads.c.status == ThreadStatus.NEGOTIATING,
        ~is_baselines(threads.c.event_id),
    )
    reviewing = reviews.c.status == ReviewStatus.RUNNING
    return [
        *(Turn(resume_event, i) for i in _claim(connection, events, events.c.run_id, *at_work)),
        *(
            Turn(resume_thread, i)
            for i in _claim(connection, threads, threads.c.negotiation_id, *negotiating)
        ),
        *(Turn(resume_review, i) for i in _claim(connection, reviews, reviews.c.id, reviewing)),
    ]


def ask_agents(turns: list[Turn]) -> None:
    """Ask the agents to carry on. If they can't be reached, they are asked again later."""
    for turn in turns:
        try:
            turn.ask(turn.id)
        except Unreachable as error:
            log.warning("The agents were not reached: %r", error.__cause__)
            return


def _claim(
    connection: Connection, table: Table, id_: Column[str], *is_turn: ColumnElement[bool]
) -> list[str]:
    """Mark the records whose turn is due as asked, and return their ids.

    One that something else holds waits for the next beat. Waiting for it here, while holding
    others, could leave both stuck.
    """
    is_due = or_(table.c.asked_at.is_(None), table.c.asked_at < now() - ASK_AGAIN_AFTER)
    free = select(id_).where(*is_turn, is_due).with_for_update(skip_locked=True)
    due = list(connection.execute(free).scalars())
    connection.execute(update(table).where(id_.in_(due)).values(asked_at=now()))
    return due
