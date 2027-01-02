"""Helpers for running evaluations on the whole Sourcing Desk."""

from contextlib import suppress
from typing import Any

from sqlalchemy import Engine, func, select

from backend.tables import evaluation_events, metadata
from backend.tests.sign_in import HELEN, signed_in
from tests.desk import Desk, Killed, restart

MAY_TAKE = 300  # Beats, with plenty to spare
ITS_OWN = {  # Tables that an evaluation writes to, beside its own
    "events",
    "rfqs",
    "threads",
    "messages",
    "moves",
    "stops",
    "submissions",
    "shortlist_entries",
    "cost_breakdowns",
    "recommendations",
    "model_calls",
}


def start(desk: Desk, contestant: str = "baseline", **changes: Any) -> str:
    """Start an evaluation as the director, and return its id."""
    body = {"set": "evaluation", "contestant": contestant} | changes
    reply = desk.client.post("/api/evaluations", json=body, headers=signed_in(HELEN))
    assert reply.status_code == 201, reply.text
    return reply.json()["id"]


def read(desk: Desk, evaluation_id: str) -> dict[str, Any]:
    """Return an evaluation in full, as people see it."""
    return desk.client.get(f"/api/evaluations/{evaluation_id}", headers=signed_in(HELEN)).json()


def stop(desk: Desk, evaluation_id: str) -> None:
    """Stop an evaluation as the director."""
    path = f"/api/evaluations/{evaluation_id}/stop"
    assert desk.client.post(path, headers=signed_in(HELEN)).status_code == 204


def finish(
    desk: Desk, evaluation_id: str, restarting: bool = False, at_once: int = 3
) -> dict[str, Any]:
    """Let time pass until an evaluation ends, perhaps restarting before every beat."""
    for _ in range(MAY_TAKE):
        if (found := read(desk, evaluation_id))["status"] != "running":
            return found
        if restarting:
            restart()
        assert running_events(desk.engine) <= at_once
        with suppress(Killed):
            desk.pass_time()
    raise AssertionError("The evaluation never ended")


def running_events(engine: Engine) -> int:
    """Return how many events have started and not ended."""
    query = select(func.count()).where(
        evaluation_events.c.started_at.is_not(None), evaluation_events.c.ended_at.is_(None)
    )
    with engine.connect() as connection:
        return connection.execute(query).scalar_one()


def rows(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Return every row of the tables that hold Voltway's real records."""
    with engine.connect() as connection:
        return {
            table.name: sorted(map(tuple, connection.execute(select(table)).all()), key=str)
            for table in metadata.sorted_tables
            if not table.name.startswith(("evaluation", "negotiation_s", "recommendation_s"))
        }
