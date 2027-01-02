"""Tests of suppliers that end a negotiation themselves."""

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.heartbeat import beat
from backend.tests.approvals import THREE_CELL_SUPPLIERS, event
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import (
    FINAL_OFFER,
    WALK_AWAY,
    Negotiator,
    counteroffer,
    leave_only_kestrel,
    quote_all,
)
from backend.tests.real_time import RealTime
from backend.tests.sign_in import signed_in
from backend.tests.supplier_sim import answer, leave

NEXT_DAY = "2027-01-13T09:00:00Z"


def _withdraw(
    client: TestClient, sim: AppStandIn, engine: Engine, real_time: RealTime, kestrel: Negotiator
) -> None:
    """Make Kestrel leave after our first counteroffer."""
    sim.received.clear()
    assert kestrel.move(1, counteroffer(unit_price="2.00")).status_code == 204
    assert leave(client, sim.received[0], NEXT_DAY).status_code == 204
    assert kestrel.thread()["status"] == "waiting_for_supplier", "It was let in before it was due"
    real_time.pass_by(minutes=1)
    beat(engine)


def test_a_supplier_that_leaves_is_done_and_the_event_goes_on(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    kestrel = leave_only_kestrel(client, seeded)
    _withdraw(client, sim, seeded, real_time, kestrel)
    thread = kestrel.thread()
    assert thread["status"] == "withdrawn"
    assert thread["messages"][-1]["offer"] is None
    assert thread["messages"][-1]["text"] == "We are ending our part."
    assert event(client)["status"] == "analyzing"
    assert kestrel.move(2, WALK_AWAY).status_code == 409


def test_the_others_carry_on_without_it(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    hanbit, mizuho = (Negotiator(client, seeded, s) for s in THREE_CELL_SUPPLIERS[1:])
    hanbit.move(1, WALK_AWAY)
    mizuho.move(1, counteroffer(unit_price="2.90"))
    _withdraw(client, sim, seeded, real_time, Negotiator(client, seeded))
    assert event(client)["status"] == "negotiating"
    assert mizuho.thread()["status"] == "waiting_for_supplier"


def test_it_still_counts_as_negotiated_with(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    hanbit, mizuho = (Negotiator(client, seeded, s) for s in THREE_CELL_SUPPLIERS[1:])
    path = f"/api/threads/{hanbit.thread_id}/leave-out"
    assert client.post(path, json={"reason": "Slow."}, headers=signed_in()).status_code == 204
    assert mizuho.move(1, FINAL_OFFER).status_code == 204
    _withdraw(client, sim, seeded, real_time, Negotiator(client, seeded))
    assert event(client)["status"] == "analyzing"
    assert not event(client)["is_sole_source"]


def test_a_supplier_receives_every_offer_of_ours_so_far(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    kestrel = leave_only_kestrel(client, seeded)
    sim.received.clear()
    kestrel.move(1, counteroffer(unit_price="2.40"))
    answer(client, sim.received[0], NEXT_DAY, "2.90")
    real_time.pass_by(minutes=1)
    beat(seeded)
    kestrel.move(2, counteroffer(unit_price="2.50"))
    sent = [[offer["unit_price"] for offer in m["offers"]] for m in sim.received]
    assert sent == [["2.40"], ["2.40", "2.50"]]
