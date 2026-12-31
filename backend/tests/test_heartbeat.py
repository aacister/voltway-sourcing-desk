"""Tests of letting in replies when they are due, and of delivering again what went unanswered."""

import logging
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update

from backend import heartbeat
from backend.heartbeat import beat, beating
from backend.tables import suppliers
from backend.tests.approvals import THREE_CELL_SUPPLIERS, approve, event
from backend.tests.apps import AppStandIn
from backend.tests.real_time import RealTime
from backend.tests.supplier_sim import answer, answer_all


def _statuses(client: TestClient) -> set[str]:
    """Return where the threads of evt-001 stand."""
    return {t["status"] for t in event(client)["threads"]}


def test_a_reply_is_unseen_until_it_is_due(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    approve(client, THREE_CELL_SUPPLIERS)
    answer(client, sim.received[0], "2027-01-12T09:00:00Z", unit_price="3.01")
    answer(client, sim.received[1], "2027-01-14T21:00:00Z", unit_price="3.28")
    quoted = []
    for seconds in (0, 2, 1, 5, 1):  # A day takes 2.1 seconds, and 2.5 more from the beat take 5.4
        real_time.pass_by(seconds=seconds)
        beat(seeded)
        threads = event(client)["threads"]
        quoted.append([t["supplier_id"] for t in threads if t["status"] == "quoted"])
        assert all(len(t["messages"]) == 1 for t in threads if t["status"] != "quoted")
    kestrel, hanbit = "kestrel-cells", "hanbit-energy"
    assert quoted == [[], [], [kestrel], [kestrel], [hanbit, kestrel]]


def test_replies_that_fell_due_while_switched_off_all_arrive(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    approve(client, THREE_CELL_SUPPLIERS)
    due = ["2027-01-12T09:00:00Z", "2027-01-13T09:00:00Z", "2027-01-14T09:00:00Z"]
    for message, due_at in zip(sim.received, due, strict=True):
        answer(client, message, due_at)
    real_time.pass_by(hours=1)
    for _ in range(8):
        beat(seeded)
        real_time.pass_by(seconds=1)
    after = event(client)
    arrived = {t["supplier_id"]: t["messages"][1]["sent_at"] for t in after["threads"]}
    assert arrived == dict(zip(THREE_CELL_SUPPLIERS, due, strict=True))
    assert after["clock"]["time"].startswith("2027-01-14T09")


def test_a_beat_stops_trying_once_the_sim_is_unreachable(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    sim.stopped = True
    approve(client, THREE_CELL_SUPPLIERS)
    real_time.pass_by(seconds=31)
    sim.refused = 0
    beat(seeded)
    assert sim.refused == 1


def test_a_message_without_a_reply_is_delivered_again(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    sim.stopped = True
    approve(client, THREE_CELL_SUPPLIERS)
    sim.stopped = False
    real_time.pass_by(seconds=30)
    beat(seeded)
    assert sim.received == []
    real_time.pass_by(seconds=1)
    beat(seeded)
    beat(seeded)
    assert [m["supplier_id"] for m in sim.received] == THREE_CELL_SUPPLIERS
    assert all(t["messages"][0]["delivered"] for t in event(client)["threads"])

    answer(client, sim.received[0])
    real_time.pass_by(seconds=31)
    beat(seeded)
    assert [m["supplier_id"] for m in sim.received[3:]] == THREE_CELL_SUPPLIERS[1:]


def test_a_supplier_blocked_since_is_not_sent_it_again(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    approve(client, THREE_CELL_SUPPLIERS)
    with seeded.begin() as connection:
        connection.execute(update(suppliers).values(status="blocked"))
    real_time.pass_by(minutes=5)
    beat(seeded)
    assert len(sim.received) == 3


def test_a_failed_beat_is_not_the_last(
    seeded: Engine, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    beats = []

    def fail_at_first(engine: Engine) -> None:
        beats.append(engine)
        if len(beats) == 1:
            raise ConnectionError("The database dropped out")

    monkeypatch.setattr(heartbeat, "SECONDS", 0.001)
    monkeypatch.setattr(heartbeat, "beat", fail_at_first)
    deadline = time.monotonic() + 5
    with caplog.at_level(logging.ERROR), beating(seeded):
        while len(beats) < 3 and time.monotonic() < deadline:
            time.sleep(0.001)
    assert len(beats) >= 3
    assert [r.message for r in caplog.records] == ["A heartbeat failed"]


def test_the_app_beats_while_it_runs(
    client: TestClient, sim: AppStandIn, monkeypatch: pytest.MonkeyPatch, seeded: Engine
) -> None:
    monkeypatch.setattr("backend.main.get_engine", lambda: seeded)
    monkeypatch.setattr(heartbeat, "SECONDS", 0.01)
    with client:
        approve(client, THREE_CELL_SUPPLIERS)
        answer_all(client, sim, "2027-01-11T09:00:00Z")
        deadline = time.monotonic() + 5
        while _statuses(client) != {"quoted"} and time.monotonic() < deadline:
            time.sleep(0.01)
    assert _statuses(client) == {"quoted"}
