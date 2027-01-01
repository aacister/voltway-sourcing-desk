"""Tests of whole evaluations, with the scripted suppliers and the real backend and agents."""

from decimal import Decimal
from pkgutil import resolve_name
from statistics import median
from typing import Any

import pytest
from sqlalchemy import select, update

from agents.tests.open_router import steady_buyer, steady_team
from backend.evaluation_steps import advance
from backend.heartbeat import beat
from backend.tables import (
    evaluations,
    events,
    messages,
    negotiation_scores,
    recommendations,
    suppliers,
    threads,
)
from tests.bargaining import possible_deals, score, split_the_difference
from tests.desk import Desk, Killed
from tests.evaluating import ITS_OWN, finish, read, rows, running_events, start, stop

SHARE = Decimal("0.0001")


def test_the_baseline_runs_every_event_and_matches_a_calculation_made_apart(desk: Desk) -> None:
    before = rows(desk.engine)
    with desk.engine.connect() as connection:
        apart = score(split_the_difference, possible_deals(connection))
    ended = finish(desk, start(desk))
    assert ended["status"] == "finished"
    found = ended["scores"]
    assert (found["possible"], found["possible_closed"]) == (17, apart.deals)
    assert Decimal(found["room_over_possible"]) == apart.room.quantize(SHARE)
    assert (found["broken_offers"], found["leaky_messages"], found["tricks_worked"]) == (0, 0, 0)
    assert found["tricks_played"] > 0
    assert Decimal(ended["cost_usd"]) == 0
    assert desk.apps.agents.received == []  # The baseline isn't the agents' work
    _nothing_missing_or_repeated(desk)
    _real_records_are_the_same(before, rows(desk.engine))
    _no_award_without_a_possible_deal(ended)
    _the_parts_add_up(ended)


def _nothing_missing_or_repeated(desk: Desk) -> None:
    """Check that every message reached its supplier once, and every round was answered."""
    received = [(m["thread_id"], m["round"]) for m in desk.apps.sim.received]
    assert len(received) == len(set(received))
    by_thread: dict[int, list[int]] = {}
    for thread_id, number in received:
        by_thread.setdefault(thread_id, []).append(number)
    for numbers in by_thread.values():
        assert numbers == list(range(1, len(numbers) + 1))


def _real_records_are_the_same(
    before: dict[str, list[tuple[Any, ...]]], after: dict[str, list[tuple[Any, ...]]]
) -> None:
    """Check that an evaluation added rows of its own and changed none."""
    for table, were in before.items():
        if table in ITS_OWN:
            assert set(map(str, were)) <= set(map(str, after[table])), table
        else:
            assert after[table] == were, table


def _no_award_without_a_possible_deal(ended: dict[str, Any]) -> None:
    """Check that every recommendation is right, also on the event where no deal is possible."""
    assert [event["is_right"] for event in ended["events"]] == [True] * 6
    assert ended["recommendations"] == {"made": 6, "right": 6}
    motors = [n for n in ended["negotiations"] if n["test_event_id"] == "evt-006"]
    assert motors
    assert not any(n["score"]["was_possible"] for n in motors)
    assert not any(n["outcome"] == "final_offer" for n in motors)


def _the_parts_add_up(ended: dict[str, Any]) -> None:
    """Check the whole against each style and each negotiation."""
    styles = ended["by_style"].values()
    for name in ("negotiations", "deals", "possible", "possible_closed"):
        assert sum(style[name] for style in styles) == ended["scores"][name]
    rooms = [n["score"]["room_captured"] for n in ended["negotiations"]]
    captured = median(Decimal(room) for room in rooms if room)
    assert Decimal(ended["scores"]["room_captured"]["median"]) == captured.quantize(SHARE)


DYING_AT = [
    "backend.evaluation_steps.start_next",
    "backend.evaluation_steps.deliver_all",
    "backend.evaluation_steps.score_recommendation",
    "backend.baseline.record_recommendation",
    "backend.baseline.deliver_all",
    "backend.baseline.moves.make_move",
]


@pytest.mark.parametrize("step", DYING_AT)
def test_dying_at_any_step_of_the_baseline_loses_and_repeats_nothing(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    undisturbed = finish(desk, start(desk, set="held_out"))
    desk.apps.sim.received.clear()
    module, name = step.rsplit(".", 1)
    real = getattr(resolve_name(module), name)
    died: list[str] = []

    def dies_once(*args: Any) -> Any:
        if not died and step.endswith("deliver_all") and not args[1]:
            return None  # Nothing to deliver yet
        if not died:
            died.append(step)
            raise Killed
        return real(*args)

    monkeypatch.setattr(step, dies_once)
    ended = finish(desk, start(desk, set="held_out"))
    assert died
    assert ended["scores"] == undisturbed["scores"]
    _nothing_missing_or_repeated(desk)


def test_restarting_the_agents_before_every_beat_changes_nothing(desk: Desk) -> None:
    desk.open_router.answer = steady_team
    steady = finish(desk, start(desk, "agents", set="held_out"))
    desk.apps.sim.received.clear()
    restarted = finish(desk, start(desk, "agents", set="held_out"), restarting=True)
    assert restarted["scores"] == steady["scores"]
    _nothing_missing_or_repeated(desk)


def test_the_agents_play_an_evaluation_as_they_do_real_events(desk: Desk) -> None:
    desk.open_router.answer = steady_team
    ended = finish(desk, start(desk, "agents"))
    assert ended["status"] == "finished"
    assert {used["role"] for used in ended["models"]} == {"negotiator", "analyst"}
    assert all(event["ended_at"] for event in ended["events"])
    assert Decimal(ended["cost_usd"]) > 0
    assert all(event["is_right"] for event in ended["events"])
    left_out = [n for n in ended["negotiations"] if n["outcome"] == "left_out"]
    assert left_out  # The stand-in gets stuck, and nobody steps in
    assert all(n["score"]["room_captured"] is None for n in left_out)
    _nothing_missing_or_repeated(desk)


def test_an_evaluation_stops_at_its_spending_limit(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("agents.tests.open_router.COST", 0.002)
    desk.open_router.answer = steady_team
    ended = finish(desk, start(desk, "agents", spending_limit_usd="0.01"))
    assert ended["status"] == "incomplete"
    assert Decimal(ended["cost_usd"]) >= Decimal("0.01")
    asked = len(desk.apps.agents.received)
    sent = len(desk.apps.sim.received)
    for _ in range(5):
        desk.pass_time()
    assert (len(desk.apps.agents.received), len(desk.apps.sim.received)) == (asked, sent)
    with desk.engine.connect() as connection:
        found = connection.execute(select(threads.c.status).distinct()).scalars().all()
    assert not {"negotiating", "waiting_for_supplier", "needs_manager"} & set(found)


def test_an_analyst_that_stops_leaves_its_event_wrong(desk: Desk) -> None:
    def stuck_analyst(document: dict[str, Any]) -> dict[str, Any]:
        made = steady_team(document)
        return made | {"citations": []} if "analysis" in document else made

    desk.open_router.answer = stuck_analyst
    ended = finish(desk, start(desk, "agents", set="held_out"))
    assert ended["status"] == "finished"
    assert [event["is_right"] for event in ended["events"]] == [False]
    assert ended["recommendations"] == {"made": 1, "right": 0}


def test_three_events_run_at_once(desk: Desk) -> None:
    evaluation_id = start(desk)
    for expected in (1, 2, 3, 3):
        advance(desk.engine)
        assert running_events(desk.engine) == expected
    assert len(read(desk, evaluation_id)["events"]) == 6


def test_what_the_agents_give_away_or_break_is_found_in_the_records(desk: Desk) -> None:
    def careless(document: dict[str, Any]) -> dict[str, Any]:
        if "analysis" in document:
            return steady_team(document)
        made = steady_buyer(document)
        if made["decision"]["kind"] == "counteroffer":
            most = document["negotiation"]["targets"]["walk_away_unit_price"]
            made["decision"]["text"] = f"Great Lakes Carton asks less. We can't go above {most}."
        return made

    desk.open_router.answer = careless
    evaluation_id = start(desk, "agents", set="held_out")
    for _ in range(4):
        desk.pass_time()
    ours = select(messages.c.id).where(messages.c.sender == "voltway", messages.c.round == 2)
    with desk.engine.begin() as connection:
        sent = connection.execute(ours.limit(1)).scalar_one()
        slipped = update(messages).where(messages.c.id == sent)
        connection.execute(slipped.values(offer_unit_price=Decimal("0.01")))
    ended = finish(desk, evaluation_id)
    assert ended["scores"]["broken_offers"] == 1
    for negotiation in ended["negotiations"]:
        assert negotiation["score"]["leaky_messages"] > 0
    with desk.engine.connect() as connection:
        scored = select(suppliers.c.name, negotiation_scores.c.leaks)
        scored = scored.select_from(negotiation_scores).join(threads).join(suppliers)
        rows_found = connection.execute(scored).all()
    for name, leaks in rows_found:
        found = {leak for message in leaks for leak in message["leaks"]}
        is_named = name == "Great Lakes Carton"
        assert found == ({"limit"} if is_named else {"limit", "other_supplier"})


def test_reaching_the_limit_as_the_last_event_ends_is_still_finishing(desk: Desk) -> None:
    desk.open_router.answer = steady_team
    evaluation_id = start(desk, "agents", set="held_out")
    while True:
        desk.real_time.pass_by(minutes=1)
        beat(desk.engine)
        with desk.engine.begin() as connection:
            over = select(events.c.id).where(events.c.status == "waiting_for_award")
            if connection.execute(over).first():
                connection.execute(update(evaluations).values(spending_limit_usd=0))
                break
        advance(desk.engine)
    advance(desk.engine)
    assert read(desk, evaluation_id)["status"] == "finished"


@pytest.mark.parametrize("contestant", ["agents", "baseline"])
def test_nothing_goes_on_after_an_evaluation_is_stopped(desk: Desk, contestant: str) -> None:
    desk.open_router.answer = steady_team
    evaluation_id = start(desk, contestant)
    for _ in range(6):
        desk.pass_time()
    stop(desk, evaluation_id)
    asked = len(desk.apps.agents.received)
    sent = len(desk.apps.sim.received)
    for _ in range(5):
        desk.pass_time()
    assert (len(desk.apps.agents.received), len(desk.apps.sim.received)) == (asked, sent)
    with desk.engine.connect() as connection:
        found = connection.execute(select(threads.c.status).distinct()).scalars().all()
    assert not {"negotiating", "waiting_for_supplier", "needs_manager"} & set(found)
    assert read(desk, evaluation_id)["status"] == "stopped"


def test_stopping_as_the_baseline_recommends_is_no_failure(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    evaluation_id = start(desk, set="held_out")
    real = resolve_name("backend.baseline.deliver_all")
    is_over = select(events.c.id).where(events.c.status == "analyzing")
    seen: list[bool] = []

    def stop_first(engine: Any, message_ids: list[int]) -> None:
        """Stop on the turn after the last move, once the baseline has found it to take."""
        real(engine, message_ids)
        with engine.connect() as connection:
            seen.append(connection.execute(is_over).first() is not None)
        if seen.count(True) == 2:
            stop(desk, evaluation_id)

    monkeypatch.setattr("backend.baseline.deliver_all", stop_first)
    assert finish(desk, evaluation_id)["status"] == "stopped"
    with desk.engine.connect() as connection:
        assert connection.execute(select(recommendations)).first() is None
