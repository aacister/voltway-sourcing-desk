"""Tests of awarding an event, and of ending one without an award, through the API."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import update

from backend.heartbeat import beat
from backend.tables import suppliers, users
from backend.tests.analyzing import HANBIT, KESTREL, MIZUHO, WORKED_EXAMPLES, Analyst
from backend.tests.approvals import AGENT_KEY, event
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import Negotiator, counteroffer, try_again
from backend.tests.planning import start_event
from backend.tests.sign_in import HELEN, MAYA, TOMAS, signed_in
from backend.tests.supplier_sim import answer


@pytest.fixture
def waiting(analyst: Analyst) -> Analyst:
    """Return evt-001 with Mizuho recommended, and waiting for its award."""
    analyst.finish(WORKED_EXAMPLES)
    assert analyst.recommend(MIZUHO).status_code == 204
    return analyst


def _end(
    client: TestClient, event_id: str = "evt-001", email: str = MAYA, reason: str = "Plans changed."
) -> Response:
    """End an event without an award."""
    path = f"/api/events/{event_id}/end"
    return client.post(path, json={"reason": reason}, headers=signed_in(email))


def test_the_director_awards_what_is_over_the_managers_limit(waiting: Analyst) -> None:
    assert all(offer["needs_director"] for offer in waiting.event()["offers"])
    refused = waiting.award(MIZUHO, MAYA)
    assert refused.status_code == 403
    assert "$885,000.00 is over your approval limit (POL-1.3)" in refused.json()["detail"]
    assert waiting.event()["award"] is None
    assert waiting.award(MIZUHO, HELEN).status_code == 204
    after = waiting.event()
    assert after["status"] == "done"
    assert after["award"].pop("approved_at")
    assert after["award"] == {
        "supplier_id": MIZUHO,
        "supplier_name": "Mizuho Ridge Cells",
        "reason": None,
        "sole_source_reason": None,
        "approved_by": "Helen Okafor",
    }
    assert waiting.award(MIZUHO, HELEN).status_code == 409


@pytest.mark.parametrize(("limit", "answer"), [("885000.00", 204), ("884999.99", 403)])
def test_the_manager_awards_up_to_their_limit(waiting: Analyst, limit: str, answer: int) -> None:
    with waiting.engine.begin() as connection:
        maya = update(users).where(users.c.id == "maya-lindqvist")
        connection.execute(maya.values(approval_limit_usd=Decimal(limit)))
    assert waiting.event()["offers"][0]["needs_director"] == (answer == 403)
    assert waiting.award(MIZUHO, MAYA).status_code == answer


def test_an_award_against_the_recommendation_needs_a_reason(waiting: Analyst) -> None:
    assert "needs a reason" in waiting.award(KESTREL).json()["detail"]
    assert waiting.award(KESTREL, reason="  ").status_code == 422
    assert waiting.award(KESTREL, reason="A second source.").status_code == 204
    assert waiting.event()["award"]["reason"] == "A second source."


def test_an_award_takes_a_final_offer_from_a_supplier_that_is_not_blocked(
    waiting: Analyst,
) -> None:
    assert "no final offer" in waiting.award(HANBIT, reason="Liked.").json()["detail"]
    with waiting.engine.begin() as connection:
        mizuho = update(suppliers).where(suppliers.c.id == MIZUHO)
        connection.execute(mizuho.values(status="blocked"))
    assert "POL-3.3" in waiting.award(MIZUHO).json()["detail"]
    assert waiting.event()["status"] == "waiting_for_award"


def test_a_sole_source_award_needs_its_own_reason(analyst: Analyst) -> None:
    """Hanbit is left out, and Kestrel too, so only Mizuho's negotiation reaches its end."""
    for supplier_id in (KESTREL, HANBIT):
        thread_id = Negotiator(analyst.client, analyst.engine, supplier_id).thread_id
        path = f"/api/threads/{thread_id}/leave-out"
        analyst.client.post(path, json={"reason": "Too slow."}, headers=signed_in())
    mizuho = next(m for m in analyst.sim.received if m["supplier_id"] == MIZUHO)
    answer(analyst.client, mizuho, unit_price="2.90")
    analyst.real_time.pass_by(minutes=1)
    beat(analyst.engine)
    Negotiator(analyst.client, analyst.engine, MIZUHO).move(1, {"kind": "final_offer"})
    analyst.recommend(MIZUHO)
    assert analyst.event()["is_sole_source"]
    assert "POL-6.4" in analyst.award(MIZUHO).json()["detail"]
    assert analyst.award(MIZUHO, sole_source_reason="Only one certified.").status_code == 204
    assert analyst.event()["award"]["sole_source_reason"] == "Only one certified."


def test_walking_away_from_the_others_is_not_sole_source(analyst: Analyst) -> None:
    analyst.finish({KESTREL: None, HANBIT: None, MIZUHO: ("2.90", "CIF")})
    analyst.recommend(MIZUHO)
    assert not analyst.event()["is_sole_source"]
    assert analyst.award(MIZUHO).status_code == 204


def test_a_reason_that_was_not_needed_is_not_recorded(waiting: Analyst) -> None:
    waiting.award(MIZUHO, reason="Cheap.", sole_source_reason="Only one.")
    award = waiting.event()["award"]
    assert (award["reason"], award["sole_source_reason"]) == (None, None)


def test_nobody_else_awards_or_ends_an_event(waiting: Analyst) -> None:
    client = waiting.client
    assert waiting.award(MIZUHO, TOMAS).status_code == 403
    assert _end(client, email=TOMAS).status_code == 403
    for operation in ("award", "end", "approve-rfq"):
        path = f"/api/events/evt-001/{operation}"
        for headers in ({"X-API-Key": AGENT_KEY}, {"Authorization": f"Bearer {AGENT_KEY}"}):
            assert client.post(path, json={}, headers=headers).status_code == 401
    assert waiting.event()["status"] == "waiting_for_award"


def test_an_event_is_not_awarded_before_the_recommendation(analyst: Analyst) -> None:
    assert analyst.award(MIZUHO).status_code == 409
    analyst.finish(WORKED_EXAMPLES)
    assert analyst.award(MIZUHO).status_code == 409


def test_ending_an_event_stops_everything_on_it(analyst: Analyst, agents: AppStandIn) -> None:
    """Kestrel has quoted, Hanbit has stopped for the manager and Mizuho hasn't answered."""
    client, sim = analyst.client, analyst.sim
    kestrel, hanbit, mizuho = sim.received
    for message in (kestrel, hanbit):
        answer(client, message)
    analyst.real_time.pass_by(seconds=31)
    beat(analyst.engine)
    negotiator = Negotiator(client, analyst.engine)
    Negotiator(client, analyst.engine, HANBIT).tell("stop", {"round": 1, "reason": "It failed."})
    before = (len(sim.received), len(agents.received))

    assert _end(client, reason=" ").status_code == 422
    assert _end(client).status_code == 204
    after = analyst.event()
    assert after["status"] == "ended"
    assert after["ending"]["reason"] == "Plans changed."
    assert after["ending"]["ended_by"] == "Maya Lindqvist"
    assert {t["status"] for t in after["threads"]} == {"left_out"}
    assert {t["left_out_by"] for t in after["threads"]} == {"Maya Lindqvist"}
    assert {t["left_out_at"] for t in after["threads"]} == {after["ending"]["ended_at"]}
    assert negotiator.move(1, counteroffer()).status_code == 409
    assert answer(client, mizuho).status_code == 409
    assert try_again(client, HANBIT).status_code == 409
    analyst.real_time.pass_by(minutes=5)
    beat(analyst.engine)
    assert (len(sim.received), len(agents.received)) == before
    assert _end(client).status_code == 409
    assert analyst.award(MIZUHO).status_code == 409


def test_an_event_can_be_ended_at_any_step_but_not_once_it_is_done(
    waiting: Analyst,
) -> None:
    client = waiting.client
    planning = start_event(client).json()["id"]
    assert _end(client, planning, HELEN).status_code == 204
    assert event(client, planning)["status"] == "ended"
    waiting.award(MIZUHO)
    assert _end(client).status_code == 409


def test_the_agents_work_ends_with_the_event(client: TestClient, analyst: Analyst) -> None:
    analyst.finish(WORKED_EXAMPLES)
    _end(client)
    assert analyst.knows() == {}
    assert analyst.recommend(MIZUHO).status_code == 409
