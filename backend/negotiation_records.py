"""Each negotiation on an event, as the category manager follows it. Ours alone."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.model_calls import Role
from backend.offers import LAST_ROUND
from backend.statuses import ThreadStatus
from backend.tables import model_calls, moves, stops, threads
from backend.thread_records import Offer, offer_in


class MoveMade(BaseModel):
    """What the negotiator decided after a round's answer, and the rules it broke, if any."""

    id: int
    round: int
    kind: Literal["counteroffer", "final_offer", "walk_away"]
    reason: str
    refusal: str | None
    decided_at: datetime
    offer: Offer | None


class NegotiationRecord(BaseModel):
    """What happened behind one thread, and what its negotiator has cost in model calls."""

    thread_id: int
    last_round: int = LAST_ROUND
    stop_reason: str | None  # Only while it is stopped
    cost_usd: Decimal
    moves: list[MoveMade]


def negotiations_of(connection: Connection, event_id: str) -> list[NegotiationRecord]:
    """Return the negotiation on each of an event's threads."""
    query = select(threads.c.id, threads.c.status).where(threads.c.event_id == event_id)
    made = _moves_by_thread(connection, event_id)
    costs = _cost_by_thread(connection, event_id)
    reasons = _last_stop_by_thread(connection, event_id)
    return [
        NegotiationRecord(
            thread_id=thread_id,
            stop_reason=reasons[thread_id] if status == ThreadStatus.NEEDS_MANAGER else None,
            cost_usd=costs[thread_id],
            moves=made[thread_id],
        )
        for thread_id, status in connection.execute(query)
    ]


def _moves_by_thread(connection: Connection, event_id: str) -> dict[int, list[MoveMade]]:
    """Return an event's moves by thread, oldest first."""
    query = select(moves).join(threads).where(threads.c.event_id == event_id).order_by(moves.c.id)
    made = defaultdict(list)
    for row in connection.execute(query).mappings():
        made[row["thread_id"]].append(MoveMade.model_validate({**row, "offer": offer_in(row)}))
    return made


def _last_stop_by_thread(connection: Connection, event_id: str) -> dict[int, str]:
    """Return why each thread last stopped, if it ever has."""
    query = select(stops.c.thread_id, stops.c.reason).join(threads).order_by(stops.c.id)
    found = connection.execute(query.where(threads.c.event_id == event_id))
    return {thread_id: reason for thread_id, reason in found}


def _cost_by_thread(connection: Connection, event_id: str) -> dict[int, Decimal]:
    """Return what each thread's negotiator has cost."""
    query = select(model_calls.c.thread_id, model_calls.c.cost_usd).join(threads)
    ours = query.where(threads.c.event_id == event_id, model_calls.c.role == Role.NEGOTIATOR)
    costs: dict[int, Decimal] = defaultdict(Decimal)
    for thread_id, cost in connection.execute(ours):
        costs[thread_id] += cost
    return costs
