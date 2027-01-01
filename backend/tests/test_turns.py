"""Tests of telling the agents when it is their turn."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.heartbeat import beat
from backend.tests.approvals import THREE_CELL_SUPPLIERS, send_rfq
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import (
    WALK_AWAY,
    Negotiator,
    counteroffer,
    leave_only_kestrel,
    quote_all,
)
from backend.tests.real_time import RealTime
from backend.tests.supplier_sim import answer, answer_all


@pytest.fixture
def negotiator(
    client: TestClient,
    sim: AppStandIn,
    agents: AppStandIn,
    seeded: Engine,
    real_time: RealTime,
) -> Negotiator:
    """Return the one negotiator still at work, just asked to take its first turn."""
    quote_all(client, sim, seeded, real_time)
    negotiator = leave_only_kestrel(client, seeded)
    sim.received.clear()
    agents.received.clear()
    return negotiator


def test_every_quote_is_a_turn_and_nothing_before_it_is(
    client: TestClient, sim: AppStandIn, agents: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    beat(seeded)
    assert agents.received == []
    answer_all(client, sim)
    real_time.pass_by(minutes=1)
    beat(seeded)
    asked = {request["negotiation_id"] for request in agents.received}
    assert asked == {Negotiator(client, seeded, s).negotiation_id for s in THREE_CELL_SUPPLIERS}


def test_the_agents_are_asked_at_once_then_every_ten_seconds(
    negotiator: Negotiator, agents: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    asked = []
    for seconds in (0, 9, 2, 9, 2):
        real_time.pass_by(seconds=seconds)
        beat(seeded)
        asked.append(len(agents.received))
    assert asked == [0, 0, 1, 1, 2]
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
    negotiator.move(1, counteroffer())
    real_time.pass_by(seconds=11)
    beat(seeded)
    assert agents.received == []
    answer(client, sim.received[0], "2027-01-12T09:00:01Z")
    beat(seeded)
    assert negotiator.thread()["status"] == "negotiating"
    assert len(agents.received) == 1
    negotiator.move(2, WALK_AWAY)
    real_time.pass_by(seconds=11)
    beat(seeded)
    assert [asked["operation"] for asked in agents.received] == ["resume_thread", "resume_event"]


def test_stopped_agents_are_asked_when_they_are_back(
    negotiator: Negotiator, agents: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    agents.stopped = True
    real_time.pass_by(seconds=11)
    beat(seeded)
    assert negotiator.thread()["status"] == "negotiating"
    agents.stopped = False
    real_time.pass_by(seconds=11)
    beat(seeded)
    assert len(agents.received) == 1
