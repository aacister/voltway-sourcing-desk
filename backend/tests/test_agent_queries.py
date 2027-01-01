"""Tests that the agents' requests stay light, as each query is a trip to Supabase."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event

from backend.tests.apps import AppStandIn
from backend.tests.negotiating import WALK_AWAY, Negotiator, counteroffer, quote_all
from backend.tests.planning import Planner
from backend.tests.real_time import RealTime

CALL = {
    "id": "gen-1",
    "model": "m",
    "instructions_version": "v1",
    "input_tokens": 3,
    "output_tokens": 9,
    "cost_usd": "0.1",
}


@pytest.fixture
def negotiator(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> Negotiator:
    """Return one of three negotiators at work on an event."""
    quote_all(client, sim, seeded, real_time)
    return Negotiator(client, seeded)


@pytest.fixture
def queries(seeded: Engine, negotiator: Negotiator) -> Iterator[list[str]]:
    """Return every statement sent to the database once the negotiator is at work."""
    sent: list[str] = []

    def note(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        sent.append(statement)

    event.listen(seeded, "before_cursor_execute", note)
    yield sent
    event.remove(seeded, "before_cursor_execute", note)


def test_a_turn_asks_the_database_little(negotiator: Negotiator, queries: list[str]) -> None:
    negotiator.knows()
    reading = len(queries)
    assert negotiator.tell("model-calls", CALL).status_code == 204
    recording = len(queries) - reading
    assert negotiator.move(1, counteroffer()).status_code == 204
    moving = len(queries) - reading - recording
    assert reading <= 12
    assert recording <= 6
    assert moving <= 24  # With the delivery that follows


def test_ending_one_of_several_negotiations_does_not_read_the_whole_event(
    negotiator: Negotiator, queries: list[str]
) -> None:
    assert negotiator.move(1, WALK_AWAY).status_code == 204
    assert len(queries) <= 18


def test_recording_a_role_s_call_does_not_read_the_whole_event(
    client: TestClient, seeded: Engine, queries: list[str]
) -> None:
    agents = Planner(client, seeded, "evt-001")
    before = len(queries)
    assert agents.tell("model-calls", CALL | {"role": "scout"}).status_code == 204
    assert len(queries) - before <= 6
