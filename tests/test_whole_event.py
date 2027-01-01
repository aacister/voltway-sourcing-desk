"""Tests of whole events, from a typed request to an award, by the real graphs and backend."""

import json
from typing import Any

import pytest
from sqlalchemy import func, select

from agents.tests.open_router import recommend_first, steady_team
from backend.tables import submissions
from backend.tests.approvals import approve, event
from backend.tests.planning import start_event
from backend.tests.sign_in import HELEN, signed_in
from tests.desk import DYING_POINTS, Desk, Killed, die_once, every_round_to, restart, rounds

MAY_TAKE = 80  # Beats, one for each reply and step, with some to spare


def _run_until(desk: Desk, status: str, restarting: bool = False) -> dict[str, Any]:
    """Let time pass until the event reaches a status, perhaps restarting before every beat."""
    for _ in range(MAY_TAKE):
        found = event(desk.client, desk.event_id)
        if found["status"] == status:
            return found
        if restarting:
            restart()
        desk.pass_time()
    raise AssertionError(f"The event never reached {status}")


def _wait(desk: Desk, restarting: bool) -> None:
    """Let time pass while the event waits for a person."""
    for _ in range(3):
        if restarting:
            restart()
        desk.pass_time()


def _award(desk: Desk, supplier_id: str) -> None:
    """Award the event as the director."""
    body = {"supplier_id": supplier_id, "reason": None, "sole_source_reason": None}
    path = f"/api/events/{desk.event_id}/award"
    assert desk.client.post(path, json=body, headers=signed_in(HELEN)).status_code == 204


@pytest.mark.parametrize("restarting", [False, True])
def test_a_typed_request_becomes_an_award(desk: Desk, restarting: bool) -> None:
    desk.open_router.answer = steady_team
    desk.event_id = start_event(desk.client, request="20,000 21700 cells.").json()["id"]
    _run_until(desk, "waiting_for_rfq_approval", restarting)
    _wait(desk, restarting)
    assert approve(desk.client, desk.event_id).status_code == 204
    compared = _run_until(desk, "waiting_for_award", restarting)
    _wait(desk, restarting)
    assert event(desk.client, desk.event_id)["recommendation"] == compared["recommendation"]
    received = [(message["thread_id"], message["round"]) for message in desk.apps.sim.received]
    assert len(received) == len(set(received))
    assert len(compared["threads"]) == 4
    for thread in compared["threads"]:
        assert rounds(thread) == every_round_to(thread["messages"][-1]["round"])
    first = compared["offers"][0]
    assert compared["recommendation"]["supplier_id"] == first["supplier_id"]
    assert f"${first['total']}" in compared["recommendation"]["explanation"]
    _award(desk, first["supplier_id"])

    done = event(desk.client, desk.event_id)
    assert (done["status"], done["award"]["supplier_id"]) == ("done", first["supplier_id"])
    assert [c["role"] for c in done["costs"]] == ["planner", "scout", "negotiator", "analyst"]
    assert desk.calls_recorded() == len(desk.open_router.requests)
    with desk.engine.connect() as connection:
        query = select(func.count()).select_from(submissions)
        assert connection.execute(query).scalar_one() == 3, "Plan, shortlist, recommendation"


def test_an_event_with_no_deal_ends_in_no_award(desk: Desk) -> None:
    desk.open_router.answer = steady_team
    desk.send_rfq("evt-006")
    compared = _run_until(desk, "waiting_for_award")
    assert compared["offers"] == []
    assert compared["recommendation"]["supplier_id"] is None


def test_an_invented_figure_goes_back_to_the_analyst(desk: Desk) -> None:
    def invents_once(document: dict[str, Any]) -> dict[str, Any]:
        made = steady_team(document)
        if "analysis" in document and not document["refused"]:
            made["explanation"] += " That saves $123,456.78."
        return made

    desk.open_router.answer = invents_once
    desk.send_rfq("evt-001")
    compared = _run_until(desk, "waiting_for_award")
    assert "123,456.78" not in compared["recommendation"]["explanation"]
    last = json.loads(desk.open_router.requests[-1]["messages"][1]["content"])
    assert "123,456.78" in last["refused"]["reason"]


@pytest.mark.parametrize(("at", "after", "calls"), DYING_POINTS)
def test_dying_during_the_comparison_recommends_once(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, at: str, after: bool, calls: int
) -> None:
    desk.open_router.answer = steady_team
    desk.send_rfq("evt-001")
    _run_until(desk, "analyzing")
    before = len(desk.open_router.requests)
    desk.open_router.answer = recommend_first
    die_once(monkeypatch, "analyzing", at, after)
    desk.real_time.pass_by(seconds=11)
    with pytest.raises(Killed):
        desk.pass_time()
    restart()
    assert _run_until(desk, "waiting_for_award")["recommendation"]
    assert len(desk.open_router.requests) - before == calls
