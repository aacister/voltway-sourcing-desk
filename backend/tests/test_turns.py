"""Tests of telling the agents when it is their turn."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.heartbeat import beat
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import WALK_AWAY, Negotiator, counteroffer, quote_all, start
from backend.tests.real_time import RealTime
from backend.tests.supplier_sim import answer


@pytest.fixture
def negotiator(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> Negotiator:
    """Return a negotiator whose first turn has just come."""
    quote_all(client, sim, seeded, real_time)
    start(client)
    sim.received.clear()
    return Negotiator(client, seeded)


def test_nobody_is_asked_before_a_negotiation_starts(
    client: TestClient, sim: AppStandIn, agents: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    beat(seeded)
    assert agents.received == []


def test_the_agents_are_asked_at_once_then_every_ten_seconds(
    negotiator: Negotiator, agents: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    asked = []
    for seconds in (0, 9, 2, 9, 2):
        real_time.pass_by(seconds=seconds)
        beat(seeded)
        asked.append(len(agents.received))
    assert asked == [1, 1, 2, 2, 3]
    request = {"operation": "resume_thread", "negotiation_id": negotiator.negotiation_id}
    assert agents.received[0] == request


def test_each_new_turn_is_asked_about_at_once(
    client: TestClient,
    negotiator: Negotiator,
    sim: AppStandIn,
    agents: AppStandIn,
    seeded: Engine,
    real_time: RealTime,
) -> None:
    beat(seeded)
    negotiator.move(1, counteroffer())
    real_time.pass_by(seconds=11)
    beat(seeded)
    assert len(agents.received) == 1
    answer(client, sim.received[0], "2027-01-12T09:00:01Z")
    beat(seeded)
    assert negotiator.thread()["status"] == "negotiating"
    assert len(agents.received) == 2
    negotiator.move(2, WALK_AWAY)
    real_time.pass_by(seconds=11)
    beat(seeded)
    assert len(agents.received) == 2


def test_stopped_agents_are_asked_when_they_are_back(
    negotiator: Negotiator, agents: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    agents.stopped = True
    beat(seeded)
    assert negotiator.thread()["status"] == "negotiating"
    agents.stopped = False
    real_time.pass_by(seconds=11)
    beat(seeded)
    assert len(agents.received) == 1
