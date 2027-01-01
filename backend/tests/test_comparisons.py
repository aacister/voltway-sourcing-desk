"""Tests of comparing the final offers, and of the analyst's recommendation, through the API."""

import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from backend.tables import cost_breakdowns
from backend.tests.analyzing import HANBIT, KESTREL, MIZUHO, WORKED_EXAMPLES, Analyst
from backend.tests.negotiating import WALK_AWAY, Negotiator, thread_with
from backend.tests.sign_in import signed_in

KESTREL_TOTAL, MIZUHO_TOTAL = "1016309.67", "907777.23"


@pytest.mark.parametrize("last", [KESTREL, HANBIT, MIZUHO])
def test_the_last_negotiation_to_end_hands_over_to_the_analyst(analyst: Analyst, last: str) -> None:
    assert analyst.event()["status"] == "negotiating"
    analyst.finish(WORKED_EXAMPLES, last)
    after = analyst.event()
    assert after["status"] == "analyzing"
    assert [o["supplier_id"] for o in after["offers"]] == [MIZUHO, KESTREL]
    again = Negotiator(analyst.client, analyst.engine, last)
    again.move(1, WALK_AWAY)
    assert analyst.event() == after


def test_the_ranking_matches_the_worked_examples_with_every_rate_and_its_date(
    analyst: Analyst,
) -> None:
    analyst.finish(WORKED_EXAMPLES)
    mizuho, kestrel = analyst.event()["offers"]
    shown = ("price", "freight", "duty", "quality_risk", "payment_credit", "total", "per_unit")
    assert [kestrel[part] for part in shown] == [
        "786000.00", "8550.00", "223224.00", "6288.00", "7752.33", KESTREL_TOTAL, "3.3877",
    ]  # fmt: skip
    assert [mizuho[part] for part in shown] == [
        "885000.00", "0.00", "30090.00", "1416.00", "8728.77", MIZUHO_TOTAL, "3.0259",
    ]  # fmt: skip
    rates = ("chargeable_weight_kg", "freight_usd_per_kg", "duty_rate_pct", "defect_rate_pct")
    assert [float(kestrel[rate]) for rate in rates] == [0.075, 0.38, 28.4, 0.4]
    assert kestrel["duty_effective_from"] == "2026-01-01"
    assert kestrel["freight_effective_from"] <= "2027-01-12"
    assert (mizuho["rank"], mizuho["more_than_first"]) == (1, "0.00")
    assert (kestrel["rank"], kestrel["more_than_first"]) == (2, "108532.44")
    assert kestrel["more_than_first_pct"] == "11.96"
    assert not analyst.event()["is_near_tie"]


@pytest.mark.parametrize(
    ("second", "is_near_tie"), [("101.00", True), ("101.01", False), ("100.00", True)]
)
def test_a_near_tie_is_within_1_percent_of_the_lower_total(
    analyst: Analyst, second: str, is_near_tie: bool
) -> None:
    analyst.finish(WORKED_EXAMPLES)
    with analyst.engine.begin() as connection:
        for supplier_id, total in ((MIZUHO, "100.00"), (KESTREL, second)):
            costs = update(cost_breakdowns).values(total=Decimal(total))
            thread_id = thread_with(analyst.client, supplier_id)
            connection.execute(costs.where(cost_breakdowns.c.thread_id == thread_id))
    assert analyst.event()["is_near_tie"] == is_near_tie


def test_leaving_out_the_last_one_hands_over_too(analyst: Analyst, client: TestClient) -> None:
    for supplier_id in (KESTREL, HANBIT, MIZUHO):
        assert analyst.event()["status"] == "negotiating"
        path = f"/api/threads/{thread_with(client, supplier_id)}/leave-out"
        client.post(path, json={"reason": "Too slow."}, headers=signed_in())
    assert (analyst.event()["status"], analyst.event()["offers"]) == ("analyzing", [])


def test_what_the_analyst_knows(analyst: Analyst) -> None:
    analyst.finish(WORKED_EXAMPLES)
    known = analyst.knows()
    flags = {"is_near_tie", "is_sole_source"}
    assert set(known) == {"rfq", "offers", "without_offer", "policy"} | flags
    assert known["is_sole_source"] is False
    assert [o["cost"]["total"] for o in known["offers"]] == [MIZUHO_TOTAL, KESTREL_TOTAL]
    assert known["offers"][1]["supplier"]["risk_score"] == 34
    hanbit = {"supplier_name": "Hanbit Energy", "outcome": "walk_away"}
    assert known["without_offer"] == [hanbit | {"last_asked_unit_price": "3.50"}]
    everything = json.dumps(known)
    for name in ("budget_usd", "target_unit", "walk_away_unit", "floor_unit", "Private."):
        assert name not in everything
    assert analyst.event()["budget_usd"] not in everything


def test_a_recommendation_waits_for_a_person(analyst: Analyst) -> None:
    analyst.finish(WORKED_EXAMPLES)
    words = "Mizuho costs $907,777.23, or 11.96% less to beat, per POL-6.1."
    for _ in range(2):
        assert analyst.recommend(MIZUHO, words).status_code in (204, 409)
    after = analyst.event()
    assert after["status"] == "waiting_for_award"
    assert after["recommendation"] == {
        "supplier_id": MIZUHO,
        "supplier_name": "Mizuho Ridge Cells",
        "explanation": words,
        "citations": [{"id": "POL-6.2", "title": "Recommendation"}],
    }


@pytest.mark.parametrize(
    ("supplier_id", "explanation", "citations", "says"),
    [
        (MIZUHO, "It saves about $108,532.", ("POL-6.2",), "given: 108,532"),
        (MIZUHO, "Our budget is $920,000.", ("POL-6.2",), "given: 920,000"),
        (MIZUHO, "As POL-9.9 says.", ("POL-6.2",), "You weren't given POL-9.9"),
        (MIZUHO, "It is best.", ("POL-5.1",), "You weren't given POL-5.1"),
        (MIZUHO, "  ", ("POL-6.2",), "explanation is empty"),
        (MIZUHO, "It is best.", (), "Cite the policy"),
        (HANBIT, "It is best.", ("POL-6.2",), "made a final offer"),
        (None, "Award nobody.", ("POL-6.2",), "made a final offer"),
    ],
)
def test_a_recommendation_that_breaks_a_rule_goes_back(
    analyst: Analyst,
    supplier_id: str | None,
    explanation: str,
    citations: tuple[str, ...],
    says: str,
) -> None:
    analyst.finish(WORKED_EXAMPLES)
    refused = analyst.recommend(supplier_id, explanation, citations)
    assert refused.status_code == 422
    assert says in refused.json()["detail"]
    assert analyst.event()["status"] == "analyzing"
    assert analyst.recommend(MIZUHO, attempt=2).status_code == 204


def test_with_no_final_offer_only_no_award_can_be_recommended(analyst: Analyst) -> None:
    analyst.finish({KESTREL: None, HANBIT: None, MIZUHO: None})
    assert analyst.event()["offers"] == []
    assert "no final offer" in analyst.recommend(MIZUHO).json()["detail"]
    assert analyst.recommend(None, "Nobody came within reach.", attempt=2).status_code == 204
    after = analyst.event()
    assert after["status"] == "waiting_for_award"
    assert after["recommendation"]["supplier_id"] is None
    assert analyst.award(MIZUHO, reason="Because.").status_code == 422
