"""Tests of three negotiations on one event at once, by the real graph, backend and Supplier Sim."""

import json
import time
from datetime import timedelta
from threading import Thread
from typing import Any

import pytest

from agents import work
from agents.negotiation import MODEL_FAILED
from agents.tests.open_router import steady_buyer
from backend.tests.approvals import THREE_CELL_SUPPLIERS, event
from backend.tests.supplier_sim import WEBHOOK, signed
from supplier_sim.conversation import DeliverMessage
from supplier_sim.personas import Style, persona
from supplier_sim.scripted import reply_to
from tests.desk import INVITED, Desk, every_round_to, rounds, saved_state

NAMES = {
    "kestrel-cells": "Kestrel Cells",
    "hanbit-energy": "Hanbit Energy",
    "mizuho-ridge-cells": "Mizuho Ridge Cells",
}
CELL, MOTOR = "cell-21700", "mid-drive-250w"
EVERY_KIND = {
    "evt-001": ["kestrel-cells", "hanbit-energy", "solenne-cellules", "mizuho-ridge-cells"],
    "evt-006": ["tianhe-drive", "formosa-torque", "balaton-electro", "ardent-motors"],
}
MAY_TAKE = 60  # Minutes, one for each reply and some to spare
STILL_AT_WORK = {"negotiating", "waiting_for_supplier"}


def _run_all(desk: Desk, event_id: str = "evt-001") -> dict[str, str]:
    """Send an event's RFQ and let time pass until no negotiation can go on. Return how each is."""
    desk.send_rfq(event_id)
    for _ in range(MAY_TAKE):
        desk.pass_time()
        found = {t["supplier_id"]: t["status"] for t in event(desk.client, event_id)["threads"]}
        if not STILL_AT_WORK & set(found.values()):
            return found
    raise AssertionError("The negotiations never ended")


def _asked_about(request: dict[str, Any]) -> str:
    """Return the supplier that a request to the model is about."""
    return json.loads(request["messages"][1]["content"])["negotiation"]["supplier_name"]


def _said_by(thread: dict[str, Any]) -> set[str]:
    """Return the prices and the texts of a supplier's messages, as JSON would hold them."""
    replies = [m for m in thread["messages"] if m["sender"] == "supplier"]
    texts = {json.dumps(m["text"]).strip('"') for m in replies}
    return texts | {m["offer"]["unit_price"] for m in replies}


def _own_prices(requests: list[dict[str, Any]]) -> set[str]:
    """Return a negotiator's own limits and offers, which may happen to equal another's price."""
    asked = [json.loads(r["messages"][1]["content"])["negotiation"] for r in requests]
    limits = {price for known in asked for price in known["targets"].values()}
    return limits | {m["offer"]["unit_price"] for k in asked for m in k["messages"] if m["offer"]}


def test_turns_taken_at_the_same_moment_do_not_disturb_each_other(desk: Desk) -> None:
    at_work: list[Thread] = []
    most_at_once = 0
    thinking = 0

    def answer(document: dict[str, Any]) -> object:
        nonlocal most_at_once, thinking
        thinking += 1
        most_at_once = max(most_at_once, thinking)
        time.sleep(0.1)
        thinking -= 1
        return steady_buyer(document)

    def take_turn(asked: dict[str, Any]) -> None:
        if asked["operation"] == "resume_thread":  # The analyst is asked once they have all ended
            at_work.append(Thread(target=work.carry_on, args=(asked["negotiation_id"],)))
            at_work[-1].start()

    def reply_a_day_later(message: dict[str, Any]) -> None:
        asked = DeliverMessage.model_validate(message)
        reply = reply_to(asked).model_copy(update={"due_at": asked.sent_at + timedelta(days=1)})
        body = reply.model_dump_json().encode()
        desk.client.post(WEBHOOK, content=body, headers=signed(body))

    desk.open_router.answer = answer
    desk.apps.agents.on_receipt = take_turn
    desk.apps.sim.on_receipt = reply_a_day_later
    desk.send_rfq("evt-001")
    deadline = time.monotonic() + 30
    found: list[dict[str, Any]] = event(desk.client)["threads"]
    while STILL_AT_WORK & {t["status"] for t in found} and time.monotonic() < deadline:
        desk.pass_time()
        time.sleep(0.02)
        found = event(desk.client)["threads"]
    for turn in at_work:
        turn.join()
    assert most_at_once > 1
    assert {t["status"] for t in found} <= {"final_offer", "walk_away"}
    for thread in found:
        assert rounds(thread) == every_round_to(thread["messages"][-1]["round"])


def test_three_negotiations_run_at_once_to_their_ends(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    ended = _run_all(desk)
    assert set(ended) == set(THREE_CELL_SUPPLIERS)
    assert set(ended.values()) <= {"final_offer", "walk_away"}
    turns = [_asked_about(r) for r in desk.open_router.requests]
    first_to_finish = min(len(turns) - turns[::-1].index(name) for name in NAMES.values())
    assert set(turns[:first_to_finish]) == set(NAMES.values()), "They took turns, one by one"


def test_one_that_stops_does_not_hold_up_the_others(desk: Desk) -> None:
    def answer(document: dict[str, Any]) -> object:
        is_hanbit = document["negotiation"]["supplier_name"] == "Hanbit Energy"
        return "Sorry, I can't." if is_hanbit else steady_buyer(document)

    desk.open_router.answer = answer
    ended = _run_all(desk)
    assert ended.pop("hanbit-energy") == "needs_manager"
    assert set(ended.values()) <= {"final_offer", "walk_away"}
    desk.watch("hanbit-energy")
    assert desk.record()["stop_reason"] == MODEL_FAILED

    desk.open_router.answer = steady_buyer
    desk.try_again()
    assert desk.run()["status"] in ("final_offer", "walk_away")


def test_no_negotiator_learns_of_another_supplier_or_the_budget(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    _run_all(desk)
    said = {t["supplier_id"]: _said_by(t) for t in event(desk.client)["threads"]}
    for supplier_id, name in NAMES.items():
        desk.watch(supplier_id)
        requests = [r for r in desk.open_router.requests if _asked_about(r) == name]
        told = json.dumps(requests)
        saved = saved_state(desk.saved()["negotiation_id"])
        assert name in told
        assert "make_move" in saved
        for other in set(NAMES) - {supplier_id}:
            secrets = said[other] - said[supplier_id] - _own_prices(requests)
            assert len(secrets) >= 2, "Too little differs to tell them apart"
            for secret in (other, NAMES[other], "1034516", *secrets):
                assert secret not in told, (name, secret)
                assert secret not in saved, (name, secret)


@pytest.mark.parametrize(("event_id", "product"), [("evt-001", CELL), ("evt-006", MOTOR)])
def test_nothing_shows_a_suppliers_limits_or_style(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, event_id: str, product: str
) -> None:
    """Whether a supplier bargains to the end, can't meet the volume or leaves."""
    monkeypatch.setitem(INVITED, event_id, EVERY_KIND[event_id])
    desk.open_router.answer = steady_buyer
    _run_all(desk, event_id)
    shown = json.dumps([event(desk.client, event_id), desk.open_router.requests]).lower()
    lowest = [str(persona(s).reservation_prices_usd[product]) for s in EVERY_KIND[event_id]]
    for secret in (*lowest, *Style, "reservation", "markup", "concession_curve", "max_quantity"):
        assert secret not in shown, secret


def test_leaving_out_one_that_is_thinking_lets_the_others_finish(desk: Desk) -> None:
    def leave_out(document: dict[str, Any]) -> object:
        if document["negotiation"]["supplier_name"] == "Hanbit Energy":
            desk.watch("hanbit-energy")
            desk.leave_out("Too slow.")
        return steady_buyer(document)

    desk.open_router.answer = leave_out
    ended = _run_all(desk)
    assert ended.pop("hanbit-energy") == "left_out"
    assert set(ended.values()) <= {"final_offer", "walk_away"}
    assert rounds(desk.thread()) == every_round_to(1)
