"""Tests of each event's clock, seen through the API."""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, update

from backend.heartbeat import beat
from backend.tables import rfqs
from backend.tests.approvals import THREE_CELL_SUPPLIERS, event, send_rfq
from backend.tests.apps import AppStandIn
from backend.tests.real_time import RealTime
from backend.tests.sign_in import HELEN, MAYA, TOMAS, signed_in
from backend.tests.supplier_sim import answer_all

OPENS = datetime.fromisoformat("2027-01-11T09:00:00Z")


def _time(client: TestClient, event_id: str = "evt-001") -> datetime:
    """Return an event's time as the API gives it."""
    return datetime.fromisoformat(event(client, event_id)["clock"]["time"])


def _set_speed(client: TestClient, speed: int, email: str = MAYA) -> Response:
    """Ask for another speed."""
    path = "/api/events/evt-001/clock-speed"
    return client.post(path, json={"speed": speed}, headers=signed_in(email))


def test_the_clock_waits_for_the_rfq(client: TestClient, real_time: RealTime) -> None:
    real_time.pass_by(days=40)
    assert _time(client) == OPENS
    assert event(client)["clock"]["speed"] == 40320


def test_changing_the_speed_does_not_start_the_clock(
    client: TestClient, real_time: RealTime
) -> None:
    assert _set_speed(client, 1).status_code == 204
    real_time.pass_by(days=1)
    assert _time(client) == OPENS


def test_everything_sent_with_an_rfq_has_the_events_time(
    client: TestClient, sim: AppStandIn, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    sent = event(client)
    times = [sent["rfq"]["approved_at"], *(t["messages"][0]["sent_at"] for t in sent["threads"])]
    assert {datetime.fromisoformat(t) for t in times} == {OPENS}
    assert {datetime.fromisoformat(m["sent_at"]) for m in sim.received} == {OPENS}


def test_the_time_does_not_jump_when_the_speed_changes(
    client: TestClient, sim: AppStandIn, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    answer_all(client, sim, "2027-01-18T09:00:00Z")
    real_time.pass_by(seconds=5)
    third_of_a_week = OPENS + timedelta(days=7) / 3
    assert _time(client) == third_of_a_week
    _set_speed(client, 1)
    assert _time(client) == third_of_a_week
    real_time.pass_by(seconds=5)
    assert _time(client) == third_of_a_week + timedelta(seconds=5)


def test_saving_the_time_loses_none_of_it(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    started = real_time.time
    answer_all(client, sim, "2027-03-01T09:00:00Z")
    real_time.each_reading_takes = timedelta(milliseconds=80)
    for _ in range(10):
        beat(seeded)
        _set_speed(client, 40320)
    assert _time(client) == OPENS + (real_time.time - started) * 40320


@pytest.mark.parametrize("email", [TOMAS, HELEN])
def test_only_the_category_manager_changes_the_speed(client: TestClient, email: str) -> None:
    assert _set_speed(client, 1, email).status_code == 403
    assert event(client)["clock"]["speed"] == 40320


def test_there_are_only_two_speeds(client: TestClient) -> None:
    assert _set_speed(client, 1000000).status_code == 422


def test_an_hour_switched_off_adds_an_hour_at_most(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    due = "2027-01-12T09:00:00Z"
    answer_all(client, sim, due)
    real_time.pass_by(hours=1)
    beat(seeded)
    after = event(client)
    assert {t["status"] for t in after["threads"]} == {"negotiating"}
    assert {t["messages"][1]["sent_at"] for t in after["threads"]} == {due}
    late = _time(client) - datetime.fromisoformat(due)
    assert timedelta(0) < late <= timedelta(hours=1)


def test_suppliers_must_have_14_days_to_quote(
    client: TestClient, sim: AppStandIn, seeded: Engine
) -> None:
    with seeded.begin() as connection:
        deadline = date(2027, 1, 24)
        connection.execute(update(rfqs).values(quote_deadline=deadline))
    refused = send_rfq(client, THREE_CELL_SUPPLIERS)
    assert refused.status_code == 422
    assert "have 13 (POL-3.4)" in refused.json()["detail"]
    assert event(client)["status"] == "waiting_for_rfq_approval"
    assert sim.received == []
