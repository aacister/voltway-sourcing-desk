"""Tests of letting in replies when they are due, and of delivering again what went unanswered."""

import logging
import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update

from backend import heartbeat
from backend.heartbeat import beat, beating
from backend.tables import suppliers
from backend.tests.approvals import THREE_CELL_SUPPLIERS, event, send_rfq
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import KESTREL, WALK_AWAY, Negotiator, counteroffer, try_again
from backend.tests.real_time import RealTime
from backend.tests.supplier_sim import answer, answer_all

DUE_DAYS = ["2027-01-12", "2027-01-30", "2027-01-30"]


def _statuses(client: TestClient) -> set[str]:
    """Return where the threads of evt-001 stand."""
    return {t["status"] for t in event(client)["threads"]}


def _time(client: TestClient) -> datetime:
    """Return the time of evt-001."""
    return datetime.fromisoformat(event(client)["clock"]["time"])


def test_a_reply_is_unseen_until_it_is_due(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    answer(client, sim.received[0], "2027-01-12T09:00:00Z", unit_price="3.01")
    answer(client, sim.received[1], "2027-01-14T21:00:00Z", unit_price="3.28")
    answer(client, sim.received[2], "2027-01-30T09:00:00Z")
    quoted = []
    for seconds in (0, 2, 1, 5, 1):  # A day takes 2.1 seconds, and 2.5 more from the beat take 5.4
        real_time.pass_by(seconds=seconds)
        beat(seeded)
        found = event(client)["threads"]
        quoted.append([t["supplier_id"] for t in found if t["status"] != "waiting_for_supplier"])
        waiting = [t for t in found if t["status"] == "waiting_for_supplier"]
        assert all(len(t["messages"]) == 1 for t in waiting)
        if quoted[-1] == [KESTREL]:
            Negotiator(client, seeded).move(1, WALK_AWAY)
    assert quoted == [[], [], [KESTREL], [KESTREL], ["hanbit-energy", KESTREL]]


def test_one_suppliers_days_do_not_pass_while_another_negotiator_thinks(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    answer(client, sim.received[0], "2027-01-12T09:00:00Z")
    answer(client, sim.received[1], "2027-01-14T09:00:00Z")
    answer(client, sim.received[2], "2027-01-30T09:00:00Z")
    real_time.pass_by(minutes=1)
    beat(seeded)
    arrived = event(client)["clock"]["time"]
    real_time.pass_by(minutes=2)
    beat(seeded)
    thinking = event(client)
    late = datetime.fromisoformat(thinking["clock"]["time"]) - datetime.fromisoformat(arrived)
    assert late == timedelta(minutes=2)
    assert [t["status"] for t in thinking["threads"]].count("negotiating") == 1

    Negotiator(client, seeded).tell("stop", {"round": 1, "reason": "The model failed."})
    real_time.pass_by(seconds=10)
    beat(seeded)
    after = event(client)
    assert [t["status"] for t in after["threads"]].count("negotiating") == 1
    assert after["clock"]["time"].startswith("2027-01-14T09")


def test_days_do_not_pass_while_a_message_is_still_being_delivered(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    for message, due_at in zip(sim.received, DUE_DAYS, strict=True):
        answer(client, message, f"{due_at}T09:00:00Z")
    real_time.pass_by(minutes=1)
    beat(seeded)
    Negotiator(client, seeded).move(1, counteroffer())
    sent = _time(client)
    real_time.pass_by(seconds=20)
    assert _time(client) - sent == timedelta(seconds=20)
    answer(client, sim.received[-1], "2027-01-13T09:00:00Z")
    real_time.pass_by(seconds=20)
    assert _time(client) >= datetime.fromisoformat("2027-01-13T09:00:00Z")


def test_time_spent_thinking_is_kept_when_the_turn_ends_or_is_tried_again(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    for message, due_at in zip(sim.received, DUE_DAYS, strict=True):
        answer(client, message, f"{due_at}T09:00:00Z")
    real_time.pass_by(minutes=1)
    beat(seeded)
    real_time.pass_by(minutes=2)
    before = _time(client)
    Negotiator(client, seeded).tell("stop", {"round": 1, "reason": "The model failed."})
    assert _time(client) == before
    real_time.pass_by(seconds=3)
    stopped = _time(client)
    assert stopped - before > timedelta(days=1)
    assert try_again(client).status_code == 204
    assert _time(client) == stopped


def test_replies_that_fell_due_while_switched_off_all_arrive(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    due = ["2027-01-12T09:00:00Z", "2027-01-13T09:00:00Z", "2027-01-14T09:00:00Z"]
    for message, due_at in zip(sim.received, due, strict=True):
        answer(client, message, due_at)
    real_time.pass_by(hours=1)
    for supplier_id in THREE_CELL_SUPPLIERS:
        beat(seeded)
        Negotiator(client, seeded, supplier_id).move(1, WALK_AWAY)
        real_time.pass_by(seconds=5)
    after = event(client)
    arrived = {t["supplier_id"]: t["messages"][1]["sent_at"] for t in after["threads"]}
    assert arrived == dict(zip(THREE_CELL_SUPPLIERS, due, strict=True))
    assert after["clock"]["time"].startswith("2027-01-14T09")


def test_a_beat_stops_trying_once_the_sim_is_unreachable(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    sim.stopped = True
    send_rfq(client, THREE_CELL_SUPPLIERS)
    real_time.pass_by(seconds=31)
    sim.refused = 0
    beat(seeded)
    assert sim.refused == 1


def test_a_message_without_a_reply_is_delivered_again(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    sim.stopped = True
    send_rfq(client, THREE_CELL_SUPPLIERS)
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
    send_rfq(client, THREE_CELL_SUPPLIERS)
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
        send_rfq(client, THREE_CELL_SUPPLIERS)
        answer_all(client, sim, "2027-01-11T09:00:00Z")
        deadline = time.monotonic() + 5
        while _statuses(client) != {"negotiating"} and time.monotonic() < deadline:
            time.sleep(0.01)
    assert _statuses(client) == {"negotiating"}
