"""Tests of the scout's shortlist, and of leaving a supplier out, through the API."""

import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Connection, Engine, select, update

from backend import replies
from backend.delivery import deliver_all
from backend.event_input import SupplierFacts
from backend.heartbeat import beat
from backend.rfq_message import RfqForSuppliers
from backend.tables import submissions, suppliers, threads
from backend.tests.approvals import (
    THREE_CELL_SUPPLIERS,
    approve,
    event,
    send_rfq,
    shortlist,
)
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import (
    WALK_AWAY,
    Negotiator,
    counteroffer,
    quote_all,
    thread_with,
    try_again,
)
from backend.tests.planning import Planner
from backend.tests.real_time import RealTime
from backend.tests.sign_in import HELEN, MAYA, TOMAS, signed_in
from backend.tests.supplier_sim import answer, answer_all

ALL_CELLS = [*THREE_CELL_SUPPLIERS, "solenne-cellules", "redwater-power"]
FRAMES = ["changhua-frameworks", "mekong-alloy", "douro-cycles"]


def _leave_out(
    client: TestClient, supplier_id: str, reason: str = "Too slow.", email: str = MAYA
) -> Response:
    """Leave a supplier out of evt-001."""
    path = f"/api/threads/{thread_with(client, supplier_id)}/leave-out"
    return client.post(path, json={"reason": reason}, headers=signed_in(email))


def test_approval_hands_the_event_to_the_scout_and_sends_nothing(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    opened = event(client)["clock"]["time"]
    assert approve(client).status_code == 204
    real_time.pass_by(days=1)
    waiting = event(client)
    assert (waiting["status"], waiting["threads"], sim.received) == ("shortlisting", [], [])
    assert waiting["clock"]["time"] == opened, "Suppliers would lose days they were promised"
    assert Planner(client, seeded, "evt-001").work()["is_agents_turn"]


def test_what_the_scout_knows(client: TestClient, seeded: Engine) -> None:
    approve(client)
    known = Planner(client, seeded, "evt-001").work()["known"]
    assert set(known) == {"rfq", "fewest", "most", "suppliers", "policy"}
    assert (known["fewest"], known["most"]) == (3, 5)
    redwater = next(s for s in known["suppliers"] if s["supplier_id"] == "redwater-power")
    assert redwater["risk_score"] == 62
    profile = client.get("/api/suppliers/redwater-power", headers=signed_in()).json()
    for figure in ("order_count", "late_pct", "rejected_pct"):
        assert redwater["history"][figure] == profile[figure]
    prices = redwater["history"]["average_price_usd_by_year"]
    assert all(1 < float(price) < 5 for price in prices.values())
    everything = json.dumps(known)
    for name, limit in event(client).items():
        if name.endswith("_usd"):
            assert name not in everything
            assert limit not in json.dumps([known["rfq"], known["policy"]])
    assert set(known["rfq"]) == set(RfqForSuppliers.model_fields)
    assert set(redwater) == set(SupplierFacts.model_fields)


def test_the_shortlist_is_recorded_with_every_reason(client: TestClient, sim: AppStandIn) -> None:
    chosen = [*THREE_CELL_SUPPLIERS, "redwater-power"]
    approve(client)
    for _ in range(2):
        assert shortlist(client, chosen, reason="A second source.").status_code == 204
    after = event(client)
    assert after["status"] == "negotiating"
    entries = {e["supplier_id"]: e for e in after["shortlist"]}
    assert set(entries) == set(ALL_CELLS)
    assert not entries["solenne-cellules"]["is_chosen"]
    assert all(e["reason"] == "A second source." for e in entries.values())
    risky = {t["supplier_id"]: t["risk_reason"] for t in after["threads"]}
    assert risky.pop("redwater-power") == "A second source."
    assert set(risky.values()) == {None}
    assert sorted(m["supplier_id"] for m in sim.received) == sorted(chosen), "Invited once each"


@pytest.mark.parametrize(
    ("event_id", "email", "chosen", "says"),
    [
        ("evt-001", MAYA, THREE_CELL_SUPPLIERS[:2], "Invite 3 to 5 suppliers (POL-3.1)"),
        ("evt-001", MAYA, [*ALL_CELLS, "ardent-motors"], "Invite 3 to 5 suppliers (POL-3.1)"),
        ("evt-001", MAYA, [*THREE_CELL_SUPPLIERS, "kestrel-cells"], "more than once (POL-3.1)"),
        ("evt-003", TOMAS, [*FRAMES, "pearl-delta-frames"], "pearl-delta-frames doesn't qualify"),
        ("evt-003", TOMAS, [*FRAMES, "ardent-motors"], "ardent-motors doesn't qualify"),
        ("evt-003", TOMAS, [*FRAMES, "no-such-supplier"], "no-such-supplier doesn't qualify"),
    ],
)
def test_a_shortlist_that_breaks_a_rule_is_refused(
    client: TestClient,
    sim: AppStandIn,
    seeded: Engine,
    event_id: str,
    email: str,
    chosen: list[str],
    says: str,
) -> None:
    refused = send_rfq(client, chosen, event_id, email)
    assert refused.status_code == 422
    assert says in refused.json()["detail"]
    after = event(client, event_id)
    assert (after["status"], after["shortlist"], after["threads"]) == ("shortlisting", [], [])
    assert sim.received == []
    with seeded.connect() as connection:
        assert says in connection.execute(select(submissions.c.refusal)).scalar_one()


def test_every_supplier_that_qualifies_needs_a_reason(client: TestClient, seeded: Engine) -> None:
    approve(client)
    blank = shortlist(client, THREE_CELL_SUPPLIERS, reason="  ").json()["detail"]
    for supplier_id in ALL_CELLS:
        assert f"{supplier_id} has no reason" in blank
    scout = Planner(client, seeded, "evt-001")
    choices = [{"supplier_id": s, "is_chosen": True, "reason": "Good."} for s in ALL_CELLS[:4]]
    body = {"turn": 1, "attempt": 2, "shortlist": {"choices": choices}}
    assert "Redwater Power is missing" in scout.tell("shortlist", body).json()["detail"]


def test_a_supplier_blocked_since_the_approval_is_not_invited(
    client: TestClient, sim: AppStandIn, seeded: Engine
) -> None:
    approve(client)
    with seeded.begin() as connection:
        kestrel = update(suppliers).where(suppliers.c.id == "kestrel-cells")
        connection.execute(kestrel.values(status="blocked"))
    assert shortlist(client, THREE_CELL_SUPPLIERS).status_code == 422
    assert sim.received == []


@pytest.mark.parametrize(
    ("still_qualify", "says"),
    [([], "No supplier qualifies"), (ALL_CELLS[:2], "Going on when only 2 qualify needs")],
)
def test_too_few_left_since_the_approval_needs_the_manager(
    client: TestClient, sim: AppStandIn, seeded: Engine, still_qualify: list[str], says: str
) -> None:
    approve(client)
    with seeded.begin() as connection:
        others = update(suppliers).where(suppliers.c.id.not_in(still_qualify))
        connection.execute(others.values(status="blocked"))
    refused = shortlist(client, still_qualify)
    assert refused.status_code == 422
    assert says in refused.json()["detail"]
    assert sim.received == []


def test_the_scout_takes_only_its_own_turn(client: TestClient, seeded: Engine) -> None:
    assert shortlist(client, THREE_CELL_SUPPLIERS).status_code == 409
    approve(client)
    scout = Planner(client, seeded, "evt-001")
    stale = scout.work()["turn"]
    scout.tell("stop", {"turn": stale, "reason": "The model failed."})
    again = client.post("/api/events/evt-001/try-again", headers=signed_in())
    assert again.status_code == 204
    choices = [{"supplier_id": s, "is_chosen": True, "reason": "Good."} for s in ALL_CELLS]
    body = {"turn": stale, "attempt": 1, "shortlist": {"choices": choices}}
    assert scout.tell("shortlist", body).status_code == 409
    assert scout.tell("shortlist", body | {"turn": stale + 1}).status_code == 204


def test_leaving_a_supplier_out_ends_its_negotiation_and_no_other(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    assert _leave_out(client, "hanbit-energy", " ").status_code == 422
    for email in (TOMAS, HELEN):
        assert _leave_out(client, "hanbit-energy", email=email).status_code == 403
    hanbit = Negotiator(client, seeded, "hanbit-energy")
    assert _leave_out(client, "hanbit-energy").status_code == 204
    left = hanbit.thread()
    assert (left["status"], left["left_out_reason"]) == ("left_out", "Too slow.")
    event = client.get("/api/events/evt-001", headers=signed_in()).json()
    assert (left["left_out_by"], left["left_out_at"]) == ("Maya Lindqvist", event["clock"]["time"])
    assert hanbit.move(1, counteroffer()).status_code == 409
    hanbit.tell("stop", {"round": 1, "reason": "Too late."})
    assert hanbit.thread()["status"] == "left_out"
    assert _leave_out(client, "hanbit-energy").status_code == 409
    assert try_again(client, "hanbit-energy").status_code == 409
    assert Negotiator(client, seeded).move(1, counteroffer()).status_code == 204


def test_one_that_has_ended_can_not_be_left_out(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    Negotiator(client, seeded).move(1, WALK_AWAY)
    assert _leave_out(client, "kestrel-cells").status_code == 409


def test_one_that_stopped_can_be_left_out(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    Negotiator(client, seeded).tell("stop", {"round": 1, "reason": "The model failed."})
    listed = client.get("/api/events", headers=signed_in()).json()
    assert [e["id"] for e in listed if e["is_stopped"]] == ["evt-001"]
    assert _leave_out(client, "kestrel-cells").status_code == 204
    listed = client.get("/api/events", headers=signed_in()).json()
    assert not any(e["is_stopped"] for e in listed)


def test_a_silent_supplier_left_out_is_not_written_to_or_waited_for(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    """Hanbit has answered, but its reply isn't due. Mizuho never answers."""
    send_rfq(client, THREE_CELL_SUPPLIERS)
    kestrel, hanbit, mizuho = sim.received
    answer(client, kestrel, "2027-01-20T09:00:00Z")
    answer(client, hanbit, "2027-01-12T09:00:00Z")
    for supplier_id in ("hanbit-energy", "mizuho-ridge-cells"):
        assert _leave_out(client, supplier_id).status_code == 204
    assert answer(client, mizuho, "2027-01-12T09:00:00Z").status_code == 409
    sent = thread_with(client, "mizuho-ridge-cells")
    message = next(t for t in event(client)["threads"] if t["id"] == sent)["messages"][0]
    resent = client.post(f"/api/messages/{message['id']}/resend", headers=signed_in())
    assert resent.status_code == 409
    real_time.pass_by(seconds=31)
    beat(seeded)
    assert len(sim.received) == 3
    found = {t["supplier_id"]: t["status"] for t in event(client)["threads"]}
    assert found == {
        "kestrel-cells": "negotiating",
        "hanbit-energy": "left_out",
        "mizuho-ridge-cells": "left_out",
    }


def test_the_same_suppliers_answer_after_a_shortlist_sent_twice(
    client: TestClient, sim: AppStandIn
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    assert shortlist(client, THREE_CELL_SUPPLIERS, attempt=2).status_code == 409
    answer_all(client, sim)
    assert len(event(client)["threads"]) == 3


def test_time_does_not_pass_for_a_supplier_left_out(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    """Kestrel needs the manager. Racing on to Hanbit's reply would use up its days."""
    send_rfq(client, THREE_CELL_SUPPLIERS)
    kestrel, hanbit, mizuho = sim.received
    for message in (kestrel, mizuho):
        answer(client, message, "2027-01-12T09:00:00Z")
    answer(client, hanbit, "2027-01-15T09:00:00Z")
    real_time.pass_by(seconds=31)
    beat(seeded)
    Negotiator(client, seeded).tell("stop", {"round": 1, "reason": "The model failed."})
    Negotiator(client, seeded, "mizuho-ridge-cells").move(1, WALK_AWAY)
    _leave_out(client, "hanbit-energy")
    before = datetime.fromisoformat(event(client)["clock"]["time"])
    real_time.pass_by(seconds=90)
    after = datetime.fromisoformat(event(client)["clock"]["time"])
    assert after - before <= timedelta(seconds=90)


def _leave_hanbit_out(seeded: Engine) -> None:
    """Leave Hanbit out at once, as another request would."""
    with seeded.begin() as connection:
        hanbit = update(threads).where(threads.c.supplier_id == "hanbit-energy")
        connection.execute(hanbit.values(status="left_out"))


def test_a_reply_that_arrives_as_its_supplier_is_left_out_is_refused(
    client: TestClient, sim: AppStandIn, seeded: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    settle = replies.settle_clock

    def left_out_first(connection: Connection, event_id: str) -> datetime:
        _leave_hanbit_out(seeded)
        return settle(connection, event_id)

    monkeypatch.setattr(replies, "settle_clock", left_out_first)
    assert answer(client, sim.received[1]).status_code == 409


def test_a_message_is_not_delivered_once_its_supplier_is_left_out(
    client: TestClient, sim: AppStandIn, seeded: Engine
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    _leave_hanbit_out(seeded)
    messages_sent = [t["messages"][0]["id"] for t in event(client)["threads"]]
    deliver_all(seeded, messages_sent)
    assert "hanbit-energy" not in [m["supplier_id"] for m in sim.received[3:]]
    assert len(sim.received) == 5
