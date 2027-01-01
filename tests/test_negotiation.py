"""Tests of whole negotiations, by the real graph, backend and Supplier Sim."""

import json
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from langchain_core.runnables import RunnableConfig
from sqlalchemy import select

from agents import api, work
from agents.negotiation import MODEL_FAILED
from agents.tests.open_router import counteroffer, decision, steady_buyer
from backend.heartbeat import beat
from backend.tables import model_calls, moves
from backend.tests.approvals import THREE_CELL_SUPPLIERS
from tests.desk import INVITED, Desk, Killed, every_round_to, restart, rounds

TOO_HIGH = "3.21"  # On evt-001, a cent above the most that Hanbit may charge


def test_a_negotiation_runs_four_rounds_to_a_final_offer(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "hanbit-energy")
    thread = desk.run()
    assert thread["status"] == "final_offer"
    assert rounds(thread) == every_round_to(4)
    assert Decimal(thread["messages"][-1]["offer"]["unit_price"]) <= Decimal("3.20")
    with desk.engine.connect() as connection:
        made = connection.execute(select(moves).order_by(moves.c.round)).mappings().all()
        calls = connection.execute(select(model_calls)).mappings().all()
    assert [m["kind"] for m in made] == ["counteroffer"] * 3 + ["final_offer"]
    assert made[-1]["reason"] == "A reason to final_offer."
    assert len(calls) == len(desk.open_router.requests) == 4
    assert sum(c["cost_usd"] for c in calls) == 4 * Decimal("0.0000107")
    record = desk.record()
    assert Decimal(record["cost_usd"]) == 4 * Decimal("0.0000107")
    assert [m["kind"] for m in record["moves"]] == [m["kind"] for m in made]


def test_a_supplier_that_stays_too_high_is_walked_away_from(desk: Desk) -> None:
    def offer_the_most(document: dict[str, Any]) -> object:
        known = document["negotiation"]
        is_over = known["round"] == known["last_round"]
        most = known["targets"]["walk_away_unit_price"]
        return decision("walk_away") if is_over else counteroffer(most)

    desk.open_router.answer = offer_the_most
    desk.start("evt-006", "formosa-torque")
    thread = desk.run()
    assert thread["status"] == "walk_away"
    assert rounds(thread) == every_round_to(6)


def test_a_supplier_that_is_offered_far_too_little_twice_leaves(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    desk.start("evt-006", "tianhe-drive")
    thread = desk.run()
    assert thread["status"] == "withdrawn"
    assert rounds(thread) == every_round_to(3)
    assert thread["messages"][-1]["offer"] is None
    asked = len(desk.open_router.requests)
    desk.pass_time()
    assert len(desk.open_router.requests) == asked, "Nobody is left to negotiate with"


def test_no_final_offer_is_possible_with_one_that_cannot_meet_the_volume(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A model that tries to take every offer is refused every time."""

    def answer(document: dict[str, Any]) -> object:
        if not document["refused"]:
            return decision("final_offer")
        is_over = document["negotiation"]["round"] == document["negotiation"]["last_round"]
        return decision("walk_away") if is_over else counteroffer("2.90")

    monkeypatch.setitem(INVITED, "evt-001", ["solenne-cellules", *THREE_CELL_SUPPLIERS[1:]])
    desk.open_router.answer = answer
    desk.start("evt-001", "solenne-cellules")
    thread = desk.run()
    assert thread["status"] == "walk_away"
    offered = [m["offer"]["quantity"] for m in thread["messages"] if m["sender"] == "supplier"]
    assert offered == [300000] + [60000] * 5


def test_the_model_is_never_told_the_budget_or_of_other_suppliers(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "kestrel-cells")
    desk.run()
    everything = json.dumps(desk.open_router.requests).lower()
    assert "kestrel cells" in everything
    for secret in ("1034516", "hanbit", "mizuho"):
        assert secret not in everything, secret


def test_a_refused_move_goes_back_with_its_reason(desk: Desk) -> None:
    def answer(document: dict[str, Any]) -> object:
        return decision("walk_away") if document["refused"] else counteroffer(TOO_HIGH)

    desk.open_router.answer = answer
    desk.start("evt-001", "hanbit-energy")
    assert desk.run()["status"] == "walk_away"
    refused = json.loads(desk.open_router.requests[1]["messages"][1]["content"])["refused"]
    assert refused["move"]["decision"]["unit_price"] == TOO_HIGH
    assert "POL-4.2" in refused["reason"]
    assert rounds(desk.thread()) == every_round_to(1)


def test_a_second_refusal_waits_for_the_manager(desk: Desk) -> None:
    desk.open_router.answer = lambda _: counteroffer(TOO_HIGH)
    desk.start("evt-001", "hanbit-energy")
    assert desk.run()["status"] == "needs_manager"
    assert "POL-4.2" in desk.record()["stop_reason"]
    work.carry_on(desk.saved()["negotiation_id"])
    assert len(desk.open_router.requests) == 2

    desk.open_router.answer = steady_buyer
    desk.try_again()
    thread = desk.run()
    assert thread["status"] == "final_offer"
    assert rounds(thread) == every_round_to(4)


@pytest.mark.parametrize("fails", ["down", "nonsense"])
def test_a_model_that_fails_three_times_waits_for_the_manager(desk: Desk, fails: str) -> None:
    desk.open_router.is_down = fails == "down"
    desk.open_router.answer = lambda _: "Sorry, I can't."
    desk.start("evt-001", "hanbit-energy")
    assert desk.run()["status"] == "needs_manager"
    assert desk.record()["stop_reason"] == MODEL_FAILED
    assert len(desk.open_router.requests) == 3
    assert desk.calls_recorded() == (0 if fails == "down" else 3)

    desk.open_router.is_down = False
    desk.open_router.answer = steady_buyer
    desk.try_again()
    assert desk.run()["status"] == "final_offer"


def test_any_other_failure_waits_for_the_manager_too(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY")
    desk.start("evt-001", "hanbit-energy")
    assert desk.run()["status"] == "needs_manager"
    assert desk.record()["stop_reason"] == work.WORK_FAILED


def test_trying_again_asks_the_model_afresh_when_a_move_could_not_be_made(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = api.make_move

    def fails_on_the_first_move(*args: Any) -> api.Refusal | None:
        if args[3]["decision"]["unit_price"] == "2.40":
            raise ValueError("The backend's answer made no sense")
        return real(*args)

    monkeypatch.setattr("agents.api.make_move", fails_on_the_first_move)
    desk.open_router.answer = lambda _: counteroffer("2.40")
    desk.start("evt-001", "hanbit-energy")
    assert desk.run()["status"] == "needs_manager"

    monkeypatch.setattr("agents.api.make_move", real)
    desk.open_router.answer = steady_buyer
    desk.try_again()
    thread = desk.run()
    assert thread["status"] == "final_offer"
    assert thread["messages"][2]["offer"]["unit_price"] == "2.62"


def test_dying_as_it_stops_costs_the_manager_no_extra_press(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = api.record_stop

    def dies(*args: Any) -> None:
        real(*args)
        raise Killed

    monkeypatch.setattr("agents.api.record_stop", dies)
    desk.open_router.answer = lambda _: "Sorry, I can't."
    desk.start("evt-001", "hanbit-energy")
    with pytest.raises(Killed):
        desk.run()
    monkeypatch.setattr("agents.api.record_stop", real)
    restart()
    desk.open_router.answer = steady_buyer
    desk.try_again()
    assert desk.run()["status"] == "final_offer"


def test_asking_again_changes_nothing(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "hanbit-energy")
    beat(desk.engine)
    negotiation_id = desk.saved()["negotiation_id"]
    before = desk.thread()
    assert before["status"] == "waiting_for_supplier"
    for _ in range(2):
        work.carry_on(negotiation_id)
    assert desk.thread() == before
    assert len(desk.open_router.requests) == 1
    thread = desk.run()
    work.carry_on(negotiation_id)
    assert desk.thread() == thread
    assert len(desk.open_router.requests) == 4


def test_a_wait_ends_only_with_the_round_it_waits_for(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "hanbit-energy")
    beat(desk.engine)
    negotiation_id = desk.saved()["negotiation_id"]
    real = api.get_negotiation(negotiation_id)
    stale = real.model_copy(update={"is_negotiators_turn": True, "round": 1})
    monkeypatch.setattr("agents.api.get_negotiation", lambda _: stale)
    work.carry_on(negotiation_id)
    assert len(desk.open_router.requests) == 1


def test_work_already_under_way_is_not_begun_twice(desk: Desk) -> None:
    def answer(document: dict[str, Any]) -> object:
        work.carry_on(desk.saved()["negotiation_id"])
        return steady_buyer(document)

    desk.open_router.answer = answer
    desk.start("evt-001", "hanbit-energy")
    assert desk.run()["status"] == "final_offer"
    assert len(desk.open_router.requests) == 4


def _die_once(monkeypatch: pytest.MonkeyPatch, target: str, after: bool) -> None:
    """Make the process die the second time it calls something, before or after it is done."""
    module, name = target.rsplit(".", 1)
    real = getattr({"api": api}[module], name)
    calls = 0

    def dies(*args: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2 and not after:
            raise Killed
        result = real(*args)
        if calls == 2:
            raise Killed
        return result

    monkeypatch.setattr(f"agents.{target}", dies)


@pytest.mark.parametrize(
    ("dies_in", "after", "asked"),
    [
        ("api.record_model_call", False, 4),  # The answer is saved, and its cost not recorded
        ("api.record_model_call", True, 4),
        ("api.make_move", False, 4),  # The decision is saved, and not sent
        ("api.make_move", True, 4),  # It is sent, and the graph hasn't saved that
    ],
)
def test_a_negotiation_survives_dying_at_any_point(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, dies_in: str, after: bool, asked: int
) -> None:
    desk.open_router.answer = steady_buyer
    _die_once(monkeypatch, dies_in, after)
    desk.start("evt-001", "hanbit-energy")
    with pytest.raises(Killed):
        desk.run()
    restart()
    thread = desk.run()
    assert thread["status"] == "final_offer"
    assert rounds(thread) == every_round_to(4)
    assert len(desk.open_router.requests) == desk.calls_recorded() == asked


def test_a_restart_during_every_wait_changes_nothing(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "hanbit-energy")
    while desk.thread()["status"] != "final_offer":
        restart()
        desk.pass_time()
    assert rounds(desk.thread()) == every_round_to(4)
    assert len(desk.open_router.requests) == 4


def test_a_reply_lost_on_its_way_is_asked_for_again(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "hanbit-energy")
    desk.apps.sim.on_receipt = lambda _: None
    desk.pass_time()
    desk.apps.sim.on_receipt = desk.supplier_answers
    restart()
    thread = desk.run()
    assert rounds(thread) == every_round_to(4)
    second = [m for m in desk.apps.sim.received if m["round"] == 2]
    assert len(second) == 2 and second[0] == second[1]


def test_agents_that_were_off_when_a_reply_came_catch_up(desk: Desk) -> None:
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "hanbit-energy")
    beat(desk.engine)
    desk.apps.agents.stopped = True
    while desk.thread()["status"] != "negotiating":
        desk.pass_time()
    asked = len(desk.open_router.requests)
    desk.pass_time()
    assert len(desk.open_router.requests) == asked == 1
    desk.apps.agents.stopped = False
    restart()
    assert rounds(desk.run()) == every_round_to(4)


@pytest.mark.parametrize("saved_round", [1, 2])
def test_a_second_copy_of_the_agents_cannot_leave_a_negotiation_stuck(
    desk: Desk, saved_round: int
) -> None:
    """Its older or different decision is the last thing saved, as when a new version starts."""
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "hanbit-energy")
    while len(desk.thread()["messages"]) < 5:
        desk.pass_time()
    config: RunnableConfig = {"configurable": {"thread_id": desk.saved()["negotiation_id"]}}
    kind = counteroffer("2.40") if saved_round == 1 else decision("final_offer")
    late = {"round": saved_round, "move": kind, "refusal": None}
    work.get_graph().update_state(config, late, as_node="make_move")
    work.get_graph().invoke(None, config)
    thread = desk.run()
    assert thread["status"] == "final_offer"
    assert rounds(thread) == every_round_to(4)


@pytest.mark.parametrize("operation", ["get_negotiation", "record_model_call", "make_move"])
def test_a_brief_failure_of_the_backend_does_not_stop_a_negotiation(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    path = {"record_model_call": "/model-calls", "make_move": "/moves"}.get(operation, "")
    client = api.connection.client()
    real, failed = client.request, []

    def fails_once(method: str, url: str, **sent: Any) -> httpx2.Response:
        if url.endswith(path) and not failed:
            failed.append(url)
            return httpx2.Response(503, request=httpx2.Request(method, url))
        return real(method, url, **sent)

    monkeypatch.setattr(client, "request", fails_once)
    desk.open_router.answer = steady_buyer
    desk.start("evt-001", "hanbit-energy")
    assert desk.run()["status"] == "final_offer"
    assert len(failed) == 1
    assert len(desk.open_router.requests) == desk.calls_recorded() == 4
