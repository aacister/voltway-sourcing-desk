"""Tests of starting an event, and of what the planner may know and do, through the API."""

import json
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from backend.tables import events, model_calls, submissions
from backend.tests.approvals import PRICES, candidates, event, send_rfq
from backend.tests.apps import AppStandIn
from backend.tests.planning import REQUEST, Planner, draft, start_event
from backend.tests.real_time import RealTime
from backend.tests.sign_in import HELEN, MAYA, TOMAS, signed_in

ASKS = {"kind": "question", "question": "How many?"}


@pytest.fixture
def planner(client: TestClient, seeded: Engine, real_time: RealTime) -> Planner:
    """Return a planner with a request to work on."""
    return Planner(client, seeded, start_event(client).json()["id"])


def _answer(planner: Planner, answer: str, email: str = MAYA) -> int:
    """Answer the last question, and return the status code."""
    asked = event(planner.client, planner.event_id)["questions"][-1]["id"]
    path = f"/api/events/{planner.event_id}/questions/{asked}/answer"
    return planner.client.post(path, json={"answer": answer}, headers=signed_in(email)).status_code


def _try_again(planner: Planner, email: str = MAYA) -> int:
    """Press Try again, and return the status code."""
    path = f"/api/events/{planner.event_id}/try-again"
    return planner.client.post(path, headers=signed_in(email)).status_code


def test_only_the_category_s_manager_starts_an_event(client: TestClient) -> None:
    assert start_event(client).status_code == 201
    assert start_event(client, TOMAS).status_code == 403
    assert start_event(client, HELEN).status_code == 403
    assert start_event(client, request="  ").status_code == 422
    found = client.get("/api/events", headers=signed_in()).json()
    assert len(found) == 7


def test_a_new_event_waits_for_the_planner(planner: Planner) -> None:
    started = event(planner.client, planner.event_id)
    assert (started["status"], started["request"]) == ("planning", REQUEST)
    assert (started["rfq"], started["budget_usd"], started["stop_reason"]) == (None, None, None)
    asked = {"quantity": 1, "delivery_by": "2027-05-01", "quote_deadline": "2027-02-01"}
    path = f"/api/events/{planner.event_id}"
    found = planner.client.get(f"{path}/candidates", params=asked, headers=signed_in())
    assert found.status_code == 409
    approval = {
        "terms": asked
        | {"specs": {}, "required_certifications": [], "ship_to": "", "payment_terms_days": 45},
        "prices": dict.fromkeys(PRICES, "1"),
        "few_suppliers_reason": None,
    }
    sent = planner.client.post(f"{path}/approve-rfq", json=approval, headers=signed_in())
    assert sent.status_code == 409


def test_the_planner_is_never_given_a_price(planner: Planner) -> None:
    known = planner.work()["known"]
    assert set(known) == {
        "today",
        "category",
        "request",
        "answers",
        "usual_delivery_place",
        "min_days_to_quote",
        "spec_library",
        "policy",
    }
    assert len(known["spec_library"]) == 10
    assert {section["id"][:5] for section in known["policy"]} == {"POL-2", "POL-3", "POL-5"}
    everything = json.dumps(known)
    for price in ("$", "_usd", "1034516", "50,000"):
        assert price not in everything, price


def test_a_draft_waits_for_approval_with_its_citations_and_prices(planner: Planner) -> None:
    plan = draft(planner.work()["known"])
    for _ in range(2):
        assert planner.submit(plan).status_code == 204
    planned = event(planner.client, planner.event_id)
    assert (planned["status"], planned["title"]) == ("waiting_for_rfq_approval", "21700 cells")
    assert [c["id"] for c in planned["rfq"]["citations"]] == ["POL-2.3", "SPEC-01"]
    assert planned["rfq"]["citations"][0]["title"] == "Required certifications"
    assert planned["rfq"]["currency"] == "USD"
    assert planned["walk_away_cost_per_unit_usd"]
    assert planner.work()["is_agents_turn"] is False
    assert planner.submit(plan, attempt=2).status_code == 409


def test_a_question_waits_for_its_answer(planner: Planner) -> None:
    assert planner.submit(ASKS).status_code == 204
    waiting = event(planner.client, planner.event_id)
    assert waiting["status"] == "needs_details"
    assert planner.work()["is_agents_turn"] is False
    assert _answer(planner, "20,000", TOMAS) == 403
    assert _answer(planner, "20,000") == 204
    assert _answer(planner, "30,000") == 409
    work = planner.work()
    assert (work["turn"], work["is_agents_turn"]) == (2, True)
    assert work["known"]["answers"] == [{"question": "How many?", "answer": "20,000"}]
    assert planner.submit(draft(work["known"])).status_code == 204  # The question, sent again late
    assert event(planner.client, planner.event_id)["status"] == "planning"
    assert planner.submit(draft(work["known"]), turn=2).status_code == 204


@pytest.mark.parametrize(
    ("changes", "says"),
    [
        ({"product": "cell-99999"}, "not a battery_cells product"),
        ({"product": "hub-motor-250w"}, "not a battery_cells product"),
        ({"required_certifications": ["ISO 9001"]}, "UN 38.3 (POL-2.3)"),
        ({"quantity": 0}, "POL-2.1"),
        ({"quantity": 10_000_001}, "POL-2.1"),
        ({"ship_to": " "}, "POL-2.1"),
        ({"specs": {}}, "POL-2.1"),
        ({"specs": {"Capacity": " "}}, "Capacity (POL-2.1)"),
        ({"title": " "}, "title (POL-2.1)"),
        ({"payment_terms_days": 61}, "POL-5.1"),
        ({"citations": ["POL-9.9", "SPEC-01"]}, "no section POL-9.9"),
        ({"citations": []}, "POL-2.1"),
    ],
)
def test_a_draft_that_breaks_a_rule_is_refused_and_recorded(
    planner: Planner, seeded: Engine, changes: dict[str, Any], says: str
) -> None:
    known = planner.work()["known"]
    for _ in range(2):
        refused = planner.submit(draft(known, **changes))
        assert refused.status_code == 422
        assert says in refused.json()["detail"]
    with seeded.connect() as connection:
        [recorded] = connection.execute(select(submissions)).mappings()
    assert says in recorded["refusal"]
    assert event(planner.client, planner.event_id)["status"] == "planning"
    assert planner.submit(draft(known), attempt=2).status_code == 204


def test_a_draft_must_leave_time_to_quote_and_to_deliver(planner: Planner) -> None:
    known = planner.work()["known"]
    today = date.fromisoformat(known["today"])
    soon = planner.submit(draft(known, quote_deadline=str(today + timedelta(days=13))))
    assert "have 13 (POL-3.4)" in soon.json()["detail"]
    early = draft(known, delivery_by=str(today + timedelta(days=14)))
    assert "after the quote deadline" in planner.submit(early, attempt=2).json()["detail"]


def test_stopped_work_starts_afresh_when_the_manager_says_so(planner: Planner) -> None:
    late = {"turn": 0, "reason": "An earlier turn."}
    planner.tell("stop", late)
    assert _try_again(planner) == 409
    for _ in range(2):
        planner.tell("stop", {"turn": 1, "reason": "The model failed."})
    stopped = event(planner.client, planner.event_id)
    assert (stopped["status"], stopped["stop_reason"]) == ("planning", "The model failed.")
    listed = planner.client.get("/api/events", headers=signed_in()).json()
    assert [e["id"] for e in listed if e["is_stopped"]] == [planner.event_id]
    assert planner.work()["is_agents_turn"] is False
    assert planner.submit(ASKS).status_code == 409
    assert _try_again(planner, TOMAS) == 403
    assert _try_again(planner) == 204
    assert event(planner.client, planner.event_id)["stop_reason"] is None
    assert planner.work()["turn"] == 2


def test_a_role_s_model_call_is_recorded_once_on_the_event(
    planner: Planner, seeded: Engine
) -> None:
    call = {
        "id": "gen-1",
        "model": "m",
        "instructions_version": "v1",
        "input_tokens": 3,
        "output_tokens": 9,
    }
    for _ in range(2):
        body = call | {"cost_usd": "0.0000107", "role": "planner"}
        assert planner.tell("model-calls", body).status_code == 204
    with seeded.connect() as connection:
        [recorded] = connection.execute(select(model_calls)).mappings()
    assert (recorded["event_id"], recorded["thread_id"]) == (planner.event_id, None)
    assert (recorded["role"], str(recorded["cost_usd"])) == ("planner", "0.0000107")


def test_a_run_from_before_a_reseed_finds_nothing(planner: Planner) -> None:
    planner.run_id = "old"
    assert planner.submit(ASKS).status_code == 404


def test_what_is_approved_is_exactly_what_is_sent(
    planner: Planner, sim: AppStandIn, seeded: Engine
) -> None:
    known = planner.work()["known"]
    planner.submit(draft(known))
    corrected = {
        "quantity": 25000,
        "ship_to": "Dayton, Ohio, US",
        "payment_terms_days": 60,
        "specs": {"Capacity": "4,800 mAh"},
        "required_certifications": ["UN 38.3", "IEC 62133-2"],
    }
    prices = {"walk_away_cost_per_unit_usd": "3.10", "budget_usd": "77500.00"}
    picked = ["hanbit-energy", "mizuho-ridge-cells", "solenne-cellules"]
    sent = send_rfq(planner.client, picked, planner.event_id, **corrected, **prices)
    assert sent.status_code == 204, sent.text
    approved = event(planner.client, planner.event_id)
    for message in sim.received:
        for name, value in corrected.items():
            assert message["rfq"][name] == approved["rfq"][name] == value
    assert len(sim.received) == 3
    assert approved["walk_away_cost_per_unit_usd"] == "3.10"
    assert approved["rfq"]["approved_by"] == "maya-lindqvist"
    assert candidates(planner.client, planner.event_id, quantity=25000)
    with seeded.connect() as connection:
        query = select(events.c.budget_usd).where(events.c.id == planner.event_id)
        assert str(connection.execute(query).scalar_one()) == "77500.00"
