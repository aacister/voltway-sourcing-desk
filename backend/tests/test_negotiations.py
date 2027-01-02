"""Tests of negotiations side by side, of what each negotiator knows, and of a whole one."""

import json
from decimal import Decimal

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update

from backend.heartbeat import beat
from backend.main import app
from backend.tables import suppliers
from backend.tests.approvals import THREE_CELL_SUPPLIERS, event, send_rfq
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import (
    AGENT_KEY,
    FINAL_OFFER,
    WALK_AWAY,
    Negotiator,
    counteroffer,
    leave_only_kestrel,
    quote_all,
    try_again,
)
from backend.tests.real_time import RealTime
from backend.tests.sign_in import HELEN, TOMAS, signed_in
from backend.tests.supplier_sim import answer

AGENT_PATHS = "/api/agent/"


def test_each_supplier_is_negotiated_with_as_soon_as_it_quotes(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    negotiators = [Negotiator(client, seeded, s) for s in THREE_CELL_SUPPLIERS]
    assert len({n.negotiation_id for n in negotiators}) == 3
    assert [n.move(1, counteroffer()).status_code for n in negotiators] == [204, 204, 204]


def test_one_that_stops_does_not_hold_up_the_others(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    kestrel, hanbit, mizuho = (Negotiator(client, seeded, s) for s in THREE_CELL_SUPPLIERS)
    kestrel.tell("stop", {"round": 1, "reason": "The model failed."})
    assert hanbit.move(1, counteroffer()).status_code == 204
    assert mizuho.move(1, WALK_AWAY).status_code == 204
    answer(client, sim.received[-1], "2027-01-14T09:00:00Z", "2.90")
    real_time.pass_by(minutes=1)
    beat(seeded)
    assert hanbit.thread()["status"] == "negotiating"
    assert kestrel.thread()["status"] == "needs_manager"
    assert try_again(client).status_code == 204
    assert kestrel.thread()["status"] == "negotiating"


def test_a_blocked_supplier_is_not_negotiated_with(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    Negotiator(client, seeded).tell("stop", {"round": 1, "reason": "The model failed."})
    with seeded.begin() as connection:
        connection.execute(update(suppliers).values(status="blocked"))
    moved = Negotiator(client, seeded, "hanbit-energy").move(1, counteroffer())
    for refused in (try_again(client), moved):
        assert refused.status_code == 422
        assert "POL-3.3" in refused.json()["detail"]


@pytest.mark.parametrize("email", [TOMAS, HELEN])
def test_only_the_category_manager_tries_again(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime, email: str
) -> None:
    quote_all(client, sim, seeded, real_time)
    assert try_again(client).status_code == 409
    Negotiator(client, seeded).tell("stop", {"round": 1, "reason": "The model failed."})
    assert try_again(client, email=email).status_code == 403
    assert try_again(client).status_code == 204
    missing = client.post("/api/threads/999/try-again", headers=signed_in())
    assert missing.status_code == 404


def test_a_negotiator_knows_nothing_of_other_suppliers_or_the_budget(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    prices = {"kestrel-cells": "3.01", "hanbit-energy": "3.28", "mizuho-ridge-cells": "3.42"}
    for message in sim.received:
        answer(client, message, unit_price=prices[message["supplier_id"]])
    real_time.pass_by(minutes=1)
    beat(seeded)
    knows = Negotiator(client, seeded).knows()

    assert knows["supplier_name"] == "Kestrel Cells"
    assert knows["targets"] == {
        "target_unit_price": "2.24",
        "walk_away_unit_price": "2.56",
        "floor_unit_price": "1.90",
    }
    assert [(m["round"], m["sender"]) for m in knows["messages"]] == [
        (1, "voltway"),
        (1, "supplier"),
    ]
    assert knows["messages"][1]["offer"]["unit_price"] == "3.01"
    assert knows["trading_room"]["max_lead_time_days"] == 107  # January 12 to May 31, less 32
    everything = json.dumps(knows).lower()
    budget = event(client)["budget_usd"]
    assert budget == "1034516.61"
    for secret in (budget, "1034516", "budget", "hanbit", "mizuho", "3.28", "3.42", "maya", "risk"):
        assert secret not in everything, secret


def test_agents_and_people_cannot_stand_in_for_each_other(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = {"X-API-Key": AGENT_KEY}
    agents = 0
    for route in iter_route_contexts(app.routes):
        path = (route.path or "").replace("{thread_id}", "1")
        for method in route.methods or []:
            if path.startswith(AGENT_PATHS):
                agents += 1
                for headers in (signed_in(), {"X-API-Key": "wrong"}, {"X-API-Key": ""}):
                    assert client.request(method, path, headers=headers).status_code == 401
            else:
                assert client.request(method, path, headers=key).status_code == 401, path
    assert agents == 10
    monkeypatch.setenv("SOURCING_API_KEY", "")
    blank = client.get(f"{AGENT_PATHS}negotiations/1", headers={"X-API-Key": ""})
    assert blank.status_code == 401


def test_people_can_follow_every_move_and_its_cost(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    negotiator = Negotiator(client, seeded)
    for call_id, cost in (("a", "0.0021"), ("b", "0.00004")):
        used = {
            "id": call_id,
            "model": "m",
            "instructions_version": "v1",
            "input_tokens": 1,
            "output_tokens": 1,
        }
        negotiator.tell("model-calls", used | {"cost_usd": cost})
    negotiator.move(1, counteroffer(unit_price="2.96"))
    negotiator.move(1, counteroffer(), attempt=2)

    found = event(client)["negotiations"]
    followed = next(n for n in found if n["thread_id"] == negotiator.thread_id)
    assert len(found) == 3
    assert followed["last_round"] == 6
    assert followed["stop_reason"] is None
    assert Decimal(followed["cost_usd"]) == Decimal("0.00214")
    refused, sent = followed["moves"]
    assert "POL-4.2" in refused["refusal"]
    assert (sent["refusal"], sent["reason"]) == (None, "Private.")
    assert sent["offer"]["unit_price"] == "2.50"


def test_a_whole_negotiation_runs_to_the_last_round(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    quote_all(client, sim, seeded, real_time)
    negotiator = leave_only_kestrel(client, seeded)
    asked = ["2.83", "2.71", "2.64", "2.60", "2.56"]
    for answered, price in enumerate(asked, start=1):
        assert negotiator.move(answered, counteroffer()).status_code == 204
        answer(client, sim.received[-1], f"2027-01-{12 + 2 * answered}T09:00:00Z", price)
        real_time.pass_by(minutes=1)
        beat(seeded)
    thread = negotiator.thread()
    rounds = [(m["round"], m["sender"]) for m in thread["messages"]]
    assert rounds == [(r, side) for r in range(1, 7) for side in ("voltway", "supplier")]
    times = [m["sent_at"] for m in thread["messages"]]
    assert times == sorted(times)

    refused = negotiator.move(6, counteroffer())
    assert refused.status_code == 422
    assert "POL-4.1" in refused.json()["detail"]
    assert negotiator.move(6, FINAL_OFFER, attempt=2).status_code == 204
    assert Decimal(thread["messages"][-1]["offer"]["unit_price"]) == Decimal("2.56")
    assert negotiator.thread()["status"] == "final_offer"
    assert negotiator.move(6, WALK_AWAY, attempt=3).status_code == 409
