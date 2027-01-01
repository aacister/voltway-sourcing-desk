"""Tests of who and what can reach an evaluation."""

import json
from threading import Semaphore
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, update

from backend.evaluation_steps import advance
from backend.heartbeat import beat, beating
from backend.tables import evaluation_events, evaluations, events, messages, threads
from backend.tests.approvals import AGENT_KEY
from backend.tests.apps import AppStandIn
from backend.tests.real_time import RealTime
from backend.tests.sign_in import HELEN, MAYA, signed_in
from backend.tests.supplier_sim import answer_all

WHO = signed_in(HELEN)


def _start(client: TestClient, test_set: str = "evaluation", **changes: Any) -> str:
    """Start an evaluation of the agents, and return its id."""
    body = {"set": test_set, "contestant": "agents"} | changes
    reply = client.post("/api/evaluations", json=body, headers=WHO)
    assert reply.status_code == 201, reply.text
    return reply.json()["id"]


@pytest.fixture
def copies(client: TestClient, seeded: Engine, real_time: RealTime) -> list[str]:
    """Start an evaluation, and return the ids of its events once the first is under way."""
    _start(client)
    advance(seeded)
    with seeded.connect() as connection:
        query = select(evaluation_events.c.event_id).order_by(evaluation_events.c.test_event_id)
        return list(connection.execute(query).scalars())


def test_only_one_evaluation_runs_at_a_time(client: TestClient) -> None:
    _start(client)
    body = {"set": "held_out", "contestant": "baseline"}
    refused = client.post("/api/evaluations", json=body, headers=WHO)
    assert refused.status_code == 409
    assert len(client.get("/api/evaluations", headers=WHO).json()) == 1


@pytest.mark.parametrize("limit", ["0", "-1", "10.01", "1.001"])
def test_a_spending_limit_is_a_sensible_amount(client: TestClient, limit: str) -> None:
    body = {"set": "evaluation", "contestant": "agents", "spending_limit_usd": limit}
    assert client.post("/api/evaluations", json=body, headers=WHO).status_code == 422


def test_a_copy_looks_like_any_event_and_people_never_meet_it(
    client: TestClient, copies: list[str], seeded: Engine
) -> None:
    assert len(copies) == 6
    listed = client.get("/api/events", headers=signed_in(MAYA)).json()
    assert sorted(event["id"] for event in listed) == [f"evt-00{n}" for n in range(1, 7)]
    with seeded.connect() as connection:
        query = select(threads.c.id, messages.c.id).join(messages).limit(1)
        thread_id, message_id = connection.execute(query).one()
    reason = {"reason": "Because."}
    tried = [
        client.get(f"/api/events/{copies[0]}", headers=signed_in(MAYA)),
        client.post(f"/api/events/{copies[0]}/end", json=reason, headers=signed_in(MAYA)),
        client.post(f"/api/events/{copies[0]}/try-again", headers=signed_in(MAYA)),
        client.post(f"/api/threads/{thread_id}/try-again", headers=signed_in(MAYA)),
        client.post(f"/api/threads/{thread_id}/leave-out", json=reason, headers=signed_in(MAYA)),
        client.post(f"/api/messages/{message_id}/resend", headers=signed_in(MAYA)),
    ]
    assert [reply.status_code for reply in tried] == [404] * 6


def _let_in_quotes(client: TestClient, sim: AppStandIn, seeded: Engine, time: RealTime) -> None:
    """Have every supplier quote, and wait for the quotes to arrive."""
    answer_all(client, sim)
    time.pass_by(minutes=1)
    beat(seeded)


def _agents_view(client: TestClient, seeded: Engine, event_id: str) -> dict[str, Any]:
    """Return what the agents are told of an event's first negotiation."""
    with seeded.connect() as connection:
        query = select(threads.c.negotiation_id).where(threads.c.event_id == event_id)
        negotiation_id = connection.execute(query.limit(1)).scalar_one()
    path = f"/api/agent/negotiations/{negotiation_id}"
    return client.get(path, headers={"X-API-Key": AGENT_KEY}).json()


def test_the_agents_cannot_tell_a_copy_from_a_real_event(
    client: TestClient, copies: list[str], sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    _let_in_quotes(client, sim, seeded, real_time)
    known = _agents_view(client, seeded, copies[0])
    assert known["may_trace"] is True
    told = json.dumps(known).lower() + json.dumps(sim.received).lower()
    assert "evaluat" not in told
    assert "evt-001" not in told


def test_held_out_work_is_not_traced(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    _start(client, "held_out")
    advance(seeded)
    _let_in_quotes(client, sim, seeded, real_time)
    with seeded.connect() as connection:
        event_id = connection.execute(select(evaluation_events.c.event_id)).scalar_one()
    assert _agents_view(client, seeded, event_id)["may_trace"] is False


def _end(seeded: Engine) -> None:
    """Spend the limit, which ends the evaluation at the next beat."""
    with seeded.begin() as connection:
        connection.execute(update(threads).values(status="walk_away"))
        connection.execute(update(evaluations).values(spending_limit_usd=0))
    advance(seeded)


@pytest.mark.parametrize("test_set", ["evaluation", "held_out"])
def test_messages_and_limits_show_only_for_the_evaluation_set_once_it_has_ended(
    client: TestClient,
    sim: AppStandIn,
    seeded: Engine,
    real_time: RealTime,
    test_set: str,
) -> None:
    evaluation_id = _start(client, test_set)
    advance(seeded)
    _let_in_quotes(client, sim, seeded, real_time)
    with seeded.connect() as connection:
        thread_id = connection.execute(select(func.min(threads.c.id))).scalar_one()
    page = f"/api/evaluations/{evaluation_id}"
    conversation = f"{page}/negotiations/{thread_id}"
    running = client.get(page, headers=WHO).json()
    assert (running["scores"], running["negotiations"]) == (None, [])
    assert client.get(conversation, headers=WHO).status_code in (403, 409)
    _end(seeded)
    ended = client.get(page, headers=WHO).json()
    shown = client.get(conversation, headers=WHO)
    limits = {n["lowest_unit_price"] is None for n in ended["negotiations"]}
    if test_set == "held_out":
        assert shown.status_code == 403
        assert limits == {True}
        assert "Our quote." not in json.dumps(ended)
    else:
        assert shown.json()["thread"]["messages"][1]["text"] == "Our quote."
        assert limits == {False}
    assert ended["status"] == "incomplete"


def test_a_conversation_is_found_only_under_its_own_evaluation(
    client: TestClient, copies: list[str]
) -> None:
    assert client.get("/api/evaluations/eval-none", headers=WHO).status_code == 404
    path = "/api/evaluations/eval-none/negotiations/1"
    assert client.get(path, headers=WHO).status_code == 404


def test_copies_start_from_the_test_events_not_the_real_ones(
    client: TestClient, seeded: Engine
) -> None:
    with seeded.begin() as connection:
        connection.execute(update(events).values(title="Changed by a person"))
    titles = [e["title"] for e in _read(client, _start(client))["events"]]
    assert "Changed by a person" not in titles


def _read(client: TestClient, evaluation_id: str) -> dict[str, Any]:
    """Return an evaluation in full."""
    return client.get(f"/api/evaluations/{evaluation_id}", headers=WHO).json()


def test_a_failing_evaluation_does_not_hold_up_real_events(
    seeded: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    beats = Semaphore(0)

    def fail(_: Engine) -> None:
        raise RuntimeError("The evaluation is broken.")

    monkeypatch.setattr("backend.heartbeat.SECONDS", 0.01)
    monkeypatch.setattr("backend.heartbeat.advance", fail)
    monkeypatch.setattr("backend.heartbeat.beat", lambda _: beats.release())
    with beating(seeded):
        assert all(beats.acquire(timeout=5) for _ in range(3))
