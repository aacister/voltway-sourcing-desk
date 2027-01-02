"""Records what every call to a model cost."""

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Connection, insert, select

from backend.tables import model_calls
from openrouter import ModelCall


class Role(StrEnum):
    """Who a call was made for."""

    PLANNER = "planner"
    SCOUT = "scout"
    NEGOTIATOR = "negotiator"
    ANALYST = "analyst"
    COST = "cost"  # This and the next two review an award
    SUPPLIER_RISK = "supplier_risk"
    POLICY = "policy"
    SUPPLIER = "supplier"  # Simulated, to word its replies
    JUDGE = "judge"  # Of an evaluation


def record_call(
    connection: Connection,
    call: ModelCall,
    role: Role,
    event_id: str,
    thread_id: int | None = None,
    review_id: str | None = None,
) -> None:
    """Record a call once, on its event, and on the negotiation or the review it was for."""
    recorded = select(model_calls.c.id).where(model_calls.c.id == call.id)
    if connection.execute(recorded).first() is None:
        made_for = {"role": role, "event_id": event_id, "thread_id": thread_id}
        made_for["review_id"] = review_id
        connection.execute(
            insert(model_calls).values(
                made_for | call.model_dump(include=set(ModelCall.model_fields))
            )
        )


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
