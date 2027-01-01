"""Records what the agents' calls to models cost."""

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Connection, insert, select

from backend.tables import model_calls


class Role(StrEnum):
    """The agent that a call was made for."""

    PLANNER = "planner"
    SCOUT = "scout"
    NEGOTIATOR = "negotiator"
    ANALYST = "analyst"


class ModelCall(BaseModel):
    """What one call to a model used."""

    id: str
    model: str
    instructions_version: str  # A short hash of their text
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal


def record_call(
    connection: Connection, call: ModelCall, role: Role, event_id: str, thread_id: int | None
) -> None:
    """Record a call once, on its event, and on its thread if it was a negotiator's."""
    recorded = select(model_calls.c.id).where(model_calls.c.id == call.id)
    if connection.execute(recorded).first() is None:
        made_for = {"role": role, "event_id": event_id, "thread_id": thread_id}
        connection.execute(insert(model_calls).values(made_for | call.model_dump()))


class RoleCost(BaseModel):
    """What one role's calls on an event have cost."""

    role: Role
    cost_usd: Decimal


def costs_by_role(connection: Connection, event_id: str) -> list[RoleCost]:
    """Return what an event has cost in model calls, in the order that the roles work."""
    query = select(model_calls.c.role, model_calls.c.cost_usd)
    costs: dict[str, Decimal] = {}
    for role, cost in connection.execute(query.where(model_calls.c.event_id == event_id)):
        costs[role] = costs.get(role, Decimal(0)) + cost
    return [RoleCost(role=role, cost_usd=costs[role]) for role in Role if role in costs]
