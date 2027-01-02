"""What an evaluation has spent on models, whoever asked them."""

from decimal import Decimal

from sqlalchemy import Connection, select

from backend.tables import evaluation_events, model_calls


def spent_on(connection: Connection, evaluation_id: str) -> Decimal:
    """Return what an evaluation's model calls have cost so far."""
    query = select(model_calls.c.cost_usd).join(
        evaluation_events, evaluation_events.c.event_id == model_calls.c.event_id
    )
    costs = connection.execute(query.where(evaluation_events.c.evaluation_id == evaluation_id))
    return sum(costs.scalars(), Decimal(0))
