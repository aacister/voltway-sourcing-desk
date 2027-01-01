"""Tests of a negotiator's moves, made as the agents make them."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update

from backend.heartbeat import beat
from backend.tables import model_calls, moves, stops, suppliers, threads
from backend.tests.approvals import THREE_CELL_SUPPLIERS, send_rfq
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import (
    FINAL_OFFER,
    WALK_AWAY,
    Negotiator,
    counteroffer,
    leave_only_kestrel,
    quote_all,
    try_again,
)
from backend.tests.real_time import RealTime
from backend.tests.supplier_sim import WEBHOOK, answer, reply_to, signed


@pytest.fixture
def negotiator(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> Negotiator:
    """Return a negotiator whose turn it is with Kestrel Cells, which quoted 3.01."""
    quote_all(client, sim, seeded, real_time)
    sim.received.clear()
    return leave_only_kestrel(client, seeded)


def _moves_of(negotiator: Negotiator, engine: Engine) -> list[Any]:
    """Return the moves recorded on a negotiation."""
    query = select(moves).where(moves.c.thread_id == negotiator.thread_id)
    with engine.connect() as connection:
        return list(connection.execute(query).mappings())


def test_a_counteroffer_reaches_the_supplier_with_its_offer(
    negotiator: Negotiator, sim: AppStandIn
) -> None:
    assert negotiator.move(1, counteroffer(unit_price="2.5")).status_code == 204
    thread = negotiator.thread()
    assert thread["status"] == "waiting_for_supplier"
    sent = thread["messages"][-1]
    assert (sent["round"], sent["sender"], sent["delivered"]) == (2, "voltway", True)
    assert sent["text"] == (
        "Lithium has eased.\n\nWe propose 300,000 units at 2.50 USD each, FOB, with a lead time "
        "of 45 days and payment net 45 days, subject to approval."
    )
    [received] = sim.received
    assert received["offers"][-1] == sent["offer"]
    assert received["offers"][-1]["unit_price"] == "2.50"
    assert received["round"] == 2
    assert "Private" not in str(received)


def test_a_reply_gives_the_negotiator_its_turn_again(
    client: TestClient,
    negotiator: Negotiator,
    sim: AppStandIn,
    seeded: Engine,
    real_time: RealTime,
) -> None:
    negotiator.move(1, counteroffer())
    assert negotiator.move(2, WALK_AWAY).status_code == 409
    answer(client, sim.received[0], "2027-01-15T09:00:00Z", unit_price="2.83")
    assert len(negotiator.knows()["messages"]) == 3
    real_time.pass_by(minutes=1)
    beat(seeded)
    assert negotiator.thread()["status"] == "negotiating"
    assert negotiator.knows()["messages"][-1]["offer"]["unit_price"] == "2.83"


def test_the_same_move_twice_is_made_once(
    negotiator: Negotiator, sim: AppStandIn, seeded: Engine
) -> None:
    for _ in range(2):
        assert negotiator.move(1, counteroffer()).status_code == 204
    assert len(_moves_of(negotiator, seeded)) == len(sim.received) == 1
    assert len(negotiator.thread()["messages"]) == 3


def test_a_refused_move_is_recorded_and_not_sent(
    negotiator: Negotiator, sim: AppStandIn, seeded: Engine
) -> None:
    reason = "The unit price is above the walk-away price of 2.56 on these terms (POL-4.2)."
    for _ in range(2):
        refused = negotiator.move(1, counteroffer(unit_price="2.57"))
        assert (refused.status_code, refused.json()["detail"]) == (422, reason)
    [recorded] = _moves_of(negotiator, seeded)
    assert recorded["refusal"] == reason
    assert str(recorded["offer_unit_price"]) == "2.57"
    assert sim.received == []
    assert negotiator.thread()["status"] == "negotiating"
    assert negotiator.move(1, counteroffer(), attempt=2).status_code == 204
    assert len(sim.received) == 1


def test_an_offer_must_leave_time_for_shipping(negotiator: Negotiator) -> None:
    """January 12 plus 107 days, and 32 more from China, is May 31, the last day to deliver."""
    late = negotiator.move(1, counteroffer(lead_time_days=108))
    assert late.status_code == 422
    assert "1 to 107 days, to deliver by 2027-05-31 after 32 days in transit" in late.text
    in_time = negotiator.move(1, counteroffer(lead_time_days=107), attempt=2)
    assert in_time.status_code == 204


def test_a_final_offer_must_be_within_the_walk_away_price(
    client: TestClient,
    negotiator: Negotiator,
    sim: AppStandIn,
    seeded: Engine,
    real_time: RealTime,
) -> None:
    refused = negotiator.move(1, FINAL_OFFER)
    assert refused.status_code == 422
    assert "POL-4.2" in refused.json()["detail"]
    negotiator.move(1, counteroffer(), attempt=2)
    answer(client, sim.received[0], "2027-01-15T09:00:00Z", unit_price="2.56")
    real_time.pass_by(minutes=1)
    beat(seeded)
    assert negotiator.move(2, FINAL_OFFER).status_code == 204
    assert negotiator.thread()["status"] == "final_offer"
    assert negotiator.move(2, WALK_AWAY, attempt=2).status_code == 409


def test_the_limit_is_on_total_cost_not_price(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    """Duty makes Kestrel's 2.62 dearer in all than Hanbit's 2.98."""
    send_rfq(client, THREE_CELL_SUPPLIERS)
    prices = {"kestrel-cells": "2.62", "hanbit-energy": "2.98", "mizuho-ridge-cells": "3.24"}
    for message in sim.received:
        answer(client, message, unit_price=prices[message["supplier_id"]])
    real_time.pass_by(minutes=1)
    beat(seeded)
    taken = {
        supplier_id: Negotiator(client, seeded, supplier_id).move(1, FINAL_OFFER).status_code
        for supplier_id in prices
    }
    assert taken == {"kestrel-cells": 422, "hanbit-energy": 204, "mizuho-ridge-cells": 422}


def test_paying_later_leaves_room_for_a_higher_price(negotiator: Negotiator) -> None:
    assert negotiator.move(1, counteroffer(unit_price="2.57")).status_code == 422
    later = counteroffer(unit_price="2.57", payment_terms_days=60)
    assert negotiator.move(1, later, attempt=2).status_code == 204


def test_a_negotiator_s_prices_follow_the_supplier_s_latest_terms(
    client: TestClient,
    negotiator: Negotiator,
    sim: AppStandIn,
    seeded: Engine,
    real_time: RealTime,
) -> None:
    """Kestrel quotes net 30 days and has us pay the freight, then offers to pay it."""
    assert negotiator.knows()["targets"]["walk_away_unit_price"] == "2.56"
    negotiator.move(1, counteroffer())
    reply = json.loads(reply_to(negotiator.thread_id, "2.58", 2, "2027-01-15T09:00:00Z"))
    reply["offer"]["incoterm"] = "DAP"
    body = json.dumps(reply).encode()
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 204
    real_time.pass_by(minutes=1)
    beat(seeded)
    assert negotiator.knows()["targets"]["walk_away_unit_price"] == "2.58"
    assert negotiator.move(2, FINAL_OFFER).status_code == 204


def test_walking_away_sends_nothing(negotiator: Negotiator, sim: AppStandIn) -> None:
    assert negotiator.move(1, WALK_AWAY).status_code == 204
    assert negotiator.thread()["status"] == "walk_away"
    assert sim.received == []


def test_a_blocked_supplier_can_only_be_walked_away_from(
    negotiator: Negotiator, sim: AppStandIn, seeded: Engine
) -> None:
    with seeded.begin() as connection:
        connection.execute(update(suppliers).values(status="blocked"))
    refused = negotiator.move(1, counteroffer())
    assert refused.json()["detail"] == "Kestrel Cells is blocked (POL-3.3)."
    assert sim.received == []
    assert negotiator.move(1, WALK_AWAY, attempt=2).status_code == 204


@pytest.mark.parametrize("answered", [0, 2, 6])
def test_a_move_must_answer_the_latest_round(negotiator: Negotiator, answered: int) -> None:
    assert negotiator.move(answered, WALK_AWAY).status_code == 409


@pytest.mark.parametrize(
    "changes",
    [{"unit_price": "0"}, {"unit_price": "-1"}, {"lead_time_days": 366}, {"incoterm": "Moon"}],
)
def test_any_offer_that_breaks_a_rule_is_recorded(
    negotiator: Negotiator, seeded: Engine, changes: dict[str, Any]
) -> None:
    refused = negotiator.move(1, counteroffer(**changes))
    assert refused.status_code == 422
    assert "POL-" in refused.json()["detail"]
    assert len(_moves_of(negotiator, seeded)) == 1


@pytest.mark.parametrize("changes", [{"unit_price": "1e30"}, {"payment_terms_days": 10**12}])
def test_what_no_record_could_hold_is_not_a_move(
    negotiator: Negotiator, changes: dict[str, Any]
) -> None:
    assert negotiator.move(1, counteroffer(**changes)).status_code == 422


def test_a_price_is_offered_and_checked_to_the_cent(
    negotiator: Negotiator, sim: AppStandIn
) -> None:
    assert negotiator.move(1, counteroffer(unit_price="2.566")).status_code == 422
    assert negotiator.move(1, counteroffer(unit_price="2.564"), attempt=2).status_code == 204
    assert sim.received[0]["offers"][-1]["unit_price"] == "2.56"


def test_the_second_refusal_in_a_row_stops_the_negotiation(
    client: TestClient, negotiator: Negotiator, sim: AppStandIn, seeded: Engine
) -> None:
    too_high = counteroffer(unit_price="2.57")
    stopped_by = []
    for attempt in (1, 2, 2, 3, 4):
        if attempt == 3:
            assert negotiator.thread()["status"] == "needs_manager"
            assert try_again(client).status_code == 204
        stopped_by.append(negotiator.move(1, too_high, attempt).json()["is_stopped"])
    assert stopped_by == [False, True, True, False, True]
    assert negotiator.thread()["status"] == "needs_manager"
    with seeded.connect() as connection:
        stopped = select(stops.c.reason).where(stops.c.thread_id == negotiator.thread_id)
        assert (
            connection.execute(stopped).scalars().all()
            == [
                "Two moves in a row broke a rule. "
                "The unit price is above the walk-away price of 2.56 on these terms (POL-4.2)."
            ]
            * 2
        )  # Both are kept
    assert sim.received == []


def test_a_move_repeated_late_still_changes_nothing(
    client: TestClient,
    negotiator: Negotiator,
    sim: AppStandIn,
    seeded: Engine,
    real_time: RealTime,
) -> None:
    def repeat() -> None:
        before = negotiator.thread()
        assert negotiator.move(1, counteroffer()).status_code == 204
        assert negotiator.thread() == before
        assert len(sim.received) == len(_moves_of(negotiator, seeded)) == 1

    negotiator.move(1, counteroffer())
    answer(client, sim.received[0], "2027-01-15T09:00:00Z", unit_price="2.83")
    repeat()
    real_time.pass_by(minutes=1)
    beat(seeded)
    repeat()
    negotiator.tell("stop", {"round": 1, "reason": "The model failed."})
    repeat()
    try_again(client)
    repeat()


def test_a_counteroffer_that_did_not_arrive_is_delivered_as_it_was_written(
    negotiator: Negotiator, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    sim.stopped = True
    negotiator.move(1, counteroffer())
    written = negotiator.thread()["messages"][-1]
    assert not written["delivered"]
    sim.stopped = False
    real_time.pass_by(seconds=31)
    beat(seeded)
    [received] = sim.received
    assert (received["text"], received["offers"]) == (written["text"], [written["offer"]])


def test_a_stopped_negotiation_carries_on_when_the_manager_says(
    client: TestClient, negotiator: Negotiator, seeded: Engine
) -> None:
    assert try_again(client).status_code == 409
    for _ in range(2):
        assert (
            negotiator.tell(
                "stop", {"round": 1, "reason": "The model can't be reached."}
            ).status_code
            == 204
        )
    assert negotiator.thread()["status"] == "needs_manager"
    with seeded.connect() as connection:
        stopped = select(stops.c.reason).where(stops.c.thread_id == negotiator.thread_id)
        assert connection.execute(stopped).scalar_one() == "The model can't be reached."
        negotiation_id = connection.execute(_negotiation_id(negotiator)).scalar_one()
    assert negotiator.move(1, WALK_AWAY).status_code == 409
    assert try_again(client).status_code == 204
    with seeded.connect() as connection:
        assert connection.execute(_negotiation_id(negotiator)).scalar_one() == negotiation_id
        assert connection.execute(stopped).scalar_one() == "The model can't be reached."  # Kept
    assert negotiator.move(1, WALK_AWAY).status_code == 204


def _negotiation_id(negotiator: Negotiator) -> Any:
    """Select a negotiation's id."""
    return select(threads.c.negotiation_id).where(threads.c.id == negotiator.thread_id)


def test_a_move_already_made_is_not_undone_by_a_stop(negotiator: Negotiator) -> None:
    negotiator.move(1, counteroffer())
    negotiator.tell("stop", {"round": 1, "reason": "Too late."})
    assert negotiator.thread()["status"] == "waiting_for_supplier"


def test_a_model_call_is_recorded_once_with_its_exact_cost(
    negotiator: Negotiator, seeded: Engine
) -> None:
    call = {"id": "gen-1", "model": "a/model", "instructions_version": "v1"}
    call |= {"input_tokens": 3000, "output_tokens": 900}
    for _ in range(2):
        body = call | {"cost_usd": "0.0000107"}
        assert negotiator.tell("model-calls", body).status_code == 204
    with seeded.connect() as connection:
        [recorded] = connection.execute(select(model_calls)).mappings()
    assert str(recorded["cost_usd"]) == "0.0000107"
    assert recorded["thread_id"] == negotiator.thread_id


def test_an_old_negotiation_cannot_act_on_a_new_one(negotiator: Negotiator, seeded: Engine) -> None:
    negotiator.negotiation_id = "from-before-the-reseed"
    assert negotiator.move(1, counteroffer()).status_code == 404
    assert negotiator.tell("stop", {"round": 1, "reason": "No."}).status_code == 404
    assert len(_moves_of(negotiator, seeded)) == 0


def test_a_late_stop_cannot_reach_a_later_round(
    client: TestClient,
    negotiator: Negotiator,
    sim: AppStandIn,
    seeded: Engine,
    real_time: RealTime,
) -> None:
    negotiator.move(1, counteroffer())
    answer(client, sim.received[0], "2027-01-15T09:00:00Z", unit_price="2.83")
    real_time.pass_by(minutes=1)
    beat(seeded)
    assert negotiator.tell("stop", {"round": 1, "reason": "Too late."}).status_code == 204
    assert negotiator.thread()["status"] == "negotiating"
    negotiator.tell("stop", {"round": 2, "reason": "In time."})
    assert negotiator.thread()["status"] == "needs_manager"
