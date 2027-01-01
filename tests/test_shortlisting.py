"""Tests of shortlisting, by the real graph and backend."""

import pytest

from agents.tests.open_router import choose_safe, steady_team
from backend.tests.approvals import approve, event
from tests.desk import DYING_POINTS, Desk, Killed, die_once, restart

SAFE = ["hanbit-energy", "kestrel-cells", "mizuho-ridge-cells", "solenne-cellules"]


def _shortlist(desk: Desk) -> None:
    """Approve evt-001's RFQ, and let the scout take its turn."""
    assert approve(desk.client).status_code == 204
    desk.pass_time()


def test_an_approved_rfq_reaches_the_shortlist_by_itself(desk: Desk) -> None:
    desk.open_router.answer = steady_team
    _shortlist(desk)
    after = event(desk.client)
    assert after["status"] == "negotiating"
    assert [t["supplier_id"] for t in after["threads"]] == SAFE
    left_out = [e for e in after["shortlist"] if not e["is_chosen"]]
    assert [(e["supplier_name"], e["reason"]) for e in left_out] == [
        ("Redwater Power", "Its risk score is 62.")
    ]
    assert desk.open_router.requests[0]["model"] == "meta/muse-ember-1.1"


def test_a_shortlist_that_is_refused_three_times_stops_the_event(desk: Desk) -> None:
    desk.open_router.answer = lambda _: {"choices": []}
    _shortlist(desk)
    stopped = event(desk.client)
    assert "The scout's work broke a rule too often." in stopped["stop_reason"]
    assert "POL-3.1" in stopped["stop_reason"]
    assert (stopped["status"], stopped["threads"]) == ("shortlisting", [])


@pytest.mark.parametrize(("at", "after", "calls"), DYING_POINTS)
def test_dying_during_the_shortlist_invites_each_supplier_once(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, at: str, after: bool, calls: int
) -> None:
    desk.only_supplier_id = "nobody"
    desk.open_router.answer = choose_safe
    die_once(monkeypatch, "shortlisting", at, after)
    with pytest.raises(Killed):
        _shortlist(desk)
    restart()
    desk.pass_time()
    assert [t["supplier_id"] for t in event(desk.client)["threads"]] == SAFE
    assert {m["supplier_id"] for m in desk.apps.sim.received[:4]} == set(SAFE)
    assert {m["round"] for m in desk.apps.sim.received} == {1}
    assert len(desk.open_router.requests) == calls
    assert desk.calls_recorded() == 1
