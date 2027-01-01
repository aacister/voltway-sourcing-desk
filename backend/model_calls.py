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


class ModelCall(BaseModel):
    """What one call to a model used."""

    id: str
    model: str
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
