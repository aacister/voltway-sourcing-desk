"""Tests of planning a whole event, by the real graph and backend."""

import json
from typing import Any

import pytest
from sqlalchemy import select

from agents.asking import MODEL_FAILED
from agents.event_work import WORK_FAILED, carry_on_event
from agents.tests.open_router import careful_planner, draft, steady_team
from backend.heartbeat import beat
from backend.tables import stops
from backend.tests.approvals import approve, event
from backend.tests.planning import start_event
from backend.tests.sign_in import signed_in
from tests.desk import DYING_POINTS, Desk, Killed, die_once, restart


def _start(desk: Desk, request: str = "20,000 21700 cells by the end of May.") -> dict[str, Any]:
    """Start an event, let the agents take their turn, and return the event."""
    desk.event_id = start_event(desk.client, request=request).json()["id"]
    return _after_a_beat(desk)


def _after_a_beat(desk: Desk) -> dict[str, Any]:
    """Return the event after the agents have been asked to work on it."""
    desk.pass_time()
    return event(desk.client, desk.event_id)


def _post(desk: Desk, path: str, body: dict[str, str] | None = None) -> None:
    """Do something to the event as its manager."""
    sent = desk.client.post(f"/api/events/{desk.event_id}/{path}", json=body, headers=signed_in())
    assert sent.status_code == 204, sent.text


def test_a_typed_request_becomes_an_rfq_and_then_negotiations(desk: Desk) -> None:
    desk.open_router.answer = steady_team
    planned = _start(desk)
    assert planned["status"] == "waiting_for_rfq_approval"
    assert planned["rfq"]["quantity"] == 20000
    assert [c["id"] for c in planned["rfq"]["citations"]] == ["POL-2.3", "SPEC-01"]
    assert len(desk.open_router.requests) == desk.calls_recorded() == 1
    assert desk.open_router.requests[0]["model"] == "meta/muse-ember-1.1"

    assert approve(desk.client, desk.event_id).status_code == 204
    for _ in range(60):
        found = _after_a_beat(desk)
        statuses = {t["status"] for t in found["threads"]}
        if statuses and statuses <= {"final_offer", "walk_away"}:
            assert len(found["threads"]) == 4
            return
    raise AssertionError("The negotiations never ended")


def test_a_request_with_no_quantity_gets_a_question_not_a_guess(desk: Desk) -> None:
    desk.open_router.answer = careful_planner
    asked = _start(desk, "We need 21700 cells by the end of May.")
    assert (asked["status"], asked["rfq"]) == ("needs_details", None)
    _after_a_beat(desk)
    assert len(desk.open_router.requests) == 1
    restart()
    _post(desk, f"questions/{asked['questions'][0]['id']}/answer", {"answer": "20,000"})
    planned = _after_a_beat(desk)
    assert planned["status"] == "waiting_for_rfq_approval"
    assert planned["rfq"]["quantity"] == 20000


def test_a_refused_draft_goes_back_and_the_third_failure_stops(desk: Desk) -> None:
    made_up = {"citations": ["POL-9.9"]}
    desk.open_router.answer = lambda document: draft(document["planning"], **made_up)
    stopped = _start(desk)
    assert "POL-9.9" in stopped["stop_reason"]
    assert len(desk.open_router.requests) == desk.calls_recorded() == 3
    document = json.loads(desk.open_router.requests[1]["messages"][1]["content"])
    assert document["refused"]["work"]["plan"]["citations"] == ["POL-9.9"]
    assert "no section POL-9.9" in document["refused"]["reason"]
    _after_a_beat(desk)
    assert len(desk.open_router.requests) == 3

    desk.open_router.answer = careful_planner
    _post(desk, "try-again")
    assert _after_a_beat(desk)["status"] == "waiting_for_rfq_approval"
    document = json.loads(desk.open_router.requests[3]["messages"][1]["content"])
    assert document["refused"] is None


@pytest.mark.parametrize("fails", ["down", "nonsense"])
def test_a_model_that_fails_stops_the_event(desk: Desk, fails: str) -> None:
    desk.open_router.is_down = fails == "down"
    desk.open_router.answer = lambda _: "Sorry."
    assert _start(desk)["stop_reason"] == MODEL_FAILED
    assert len(desk.open_router.requests) == 3


def test_any_other_failure_stops_the_event_too(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert _start(desk)["stop_reason"] == WORK_FAILED
    monkeypatch.setenv("OPENROUTER_API_KEY", "open-router-key")
    desk.open_router.answer = careful_planner
    _post(desk, "try-again")
    assert _after_a_beat(desk)["status"] == "waiting_for_rfq_approval"


@pytest.mark.parametrize(
    ("at", "after", "calls"),
    DYING_POINTS,
)
def test_planning_survives_dying_at_any_point(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, at: str, after: bool, calls: int
) -> None:
    die_once(monkeypatch, "planning", at, after)
    desk.open_router.answer = careful_planner
    with pytest.raises(Killed):
        _start(desk)
    restart()
    assert _after_a_beat(desk)["status"] == "waiting_for_rfq_approval"
    assert len(desk.open_router.requests) == calls
    assert desk.calls_recorded() == 1


@pytest.mark.parametrize("after", [False, True])
def test_stopping_survives_dying_too(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, after: bool
) -> None:
    die_once(monkeypatch, "planning", "stop_event_work", after)
    desk.open_router.answer = lambda _: "Sorry."
    with pytest.raises(Killed):
        _start(desk)
    restart()
    assert _after_a_beat(desk)["stop_reason"] == MODEL_FAILED
    with desk.engine.connect() as connection:
        assert len(connection.execute(select(stops)).all()) == 1
    assert len(desk.open_router.requests) == 3
    desk.open_router.answer = careful_planner
    _post(desk, "try-again")
    assert _after_a_beat(desk)["status"] == "waiting_for_rfq_approval"


def test_asking_again_changes_nothing(desk: Desk) -> None:
    desk.open_router.answer = careful_planner
    planned = _start(desk)
    for asked in desk.apps.agents.received:
        carry_on_event(asked["run_id"])
    beat(desk.engine)
    assert event(desk.client, desk.event_id) == planned
    assert len(desk.open_router.requests) == 1
