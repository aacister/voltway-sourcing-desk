"""Tests of approving an RFQ and sending it to suppliers."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update

from backend.tables import suppliers
from backend.tests.approvals import (
    THREE_CELL_SUPPLIERS,
    approve,
    candidates,
    event,
    send_rfq,
    shortlist,
)
from backend.tests.apps import AppStandIn
from backend.tests.sign_in import HELEN, TOMAS, signed_in


def test_an_approved_rfq_reaches_every_invited_supplier(
    client: TestClient, sim: AppStandIn
) -> None:
    assert send_rfq(client, THREE_CELL_SUPPLIERS).status_code == 204
    approved = event(client)
    assert approved["status"] == "negotiating"
    assert approved["rfq"]["approved_by"] == "maya-lindqvist"
    assert approved["rfq"]["approved_at"]
    assert [t["supplier_name"] for t in approved["threads"]] == [
        "Hanbit Energy",
        "Kestrel Cells",
        "Mizuho Ridge Cells",
    ]
    for thread in approved["threads"]:
        assert thread["status"] == "waiting_for_supplier"
        assert [(m["sender"], m["delivered"]) for m in thread["messages"]] == [("voltway", True)]
    assert [m["supplier_id"] for m in sim.received] == THREE_CELL_SUPPLIERS


def test_no_supplier_of_a_test_event_is_too_far_away(client: TestClient) -> None:
    found = client.get("/api/events", headers=signed_in()).json()
    assert len(found) == 6
    for listed in found:
        found_for_it = candidates(client, listed["id"])
        assert len([c for c in found_for_it if not c["refusals"]]) >= 3, listed["id"]
        assert "days to deliver" not in str(found_for_it)


def test_a_supplier_must_have_time_to_make_and_ship_the_goods(
    client: TestClient, seeded: Engine
) -> None:
    """From the quote deadline, January 25, to May 31 is 126 days, and 32 are at sea."""
    for lead_time, refusals in ((94, 0), (95, 1)):
        with seeded.begin() as connection:
            kestrel = update(suppliers).where(suppliers.c.id == "kestrel-cells")
            connection.execute(kestrel.values(lead_time_days=lead_time))
        candidate = next(c for c in candidates(client) if c["supplier"]["id"] == "kestrel-cells")
        assert len(candidate["refusals"]) == refusals
    assert "Needs 127 days to deliver, and has 126" in candidate["refusals"][0]["reason"]


def test_suppliers_are_told_nothing_confidential(client: TestClient, sim: AppStandIn) -> None:
    before = event(client)
    send_rfq(client, THREE_CELL_SUPPLIERS)
    limits = [value for name, value in before.items() if name.endswith("_usd")]
    assert len(limits) == 4
    names = {"kestrel-cells": "Kestrel", "hanbit-energy": "Hanbit", "mizuho-ridge-cells": "Mizuho"}
    for message in sim.received:
        assert message.keys() == {
            "operation",
            "thread_id",
            "round",
            "sent_at",
            "supplier_id",
            "text",
            "rfq",
            "offers",
        }
        assert message["offers"] == []
        sent = json.dumps(message)
        others = [n for s, n in names.items() if s != message["supplier_id"]]
        other_ids = [s for s in names if s != message["supplier_id"]]
        for secret in [*limits, *others, *other_ids, "budget", "target", "walk", "floor", "maya"]:
            assert secret not in sent, secret


def test_every_supplier_gets_the_same_rfq(client: TestClient, sim: AppStandIn) -> None:
    send_rfq(client, THREE_CELL_SUPPLIERS)
    first, *others = [(m["text"], m["rfq"]) for m in sim.received]
    assert len(others) == 2
    assert all(other == first for other in others)
    assert first[1]["quote_deadline"] == "2027-01-25"
    assert "300,000 units of cell-21700" in first[0]


@pytest.mark.parametrize("email", [TOMAS, HELEN])
def test_only_the_category_manager_approves(
    client: TestClient, sim: AppStandIn, email: str
) -> None:
    assert approve(client, email=email).status_code == 403
    assert event(client)["status"] == "waiting_for_rfq_approval"
    assert sim.received == []


def test_an_rfq_is_approved_once(client: TestClient, sim: AppStandIn) -> None:
    assert send_rfq(client, THREE_CELL_SUPPLIERS).status_code == 204
    again = approve(client)
    assert again.status_code == 409
    assert len(event(client)["threads"]) == len(sim.received) == 3


def test_too_few_suppliers_need_a_reason_and_none_is_refused(
    client: TestClient, sim: AppStandIn
) -> None:
    """Only Solenne and Redwater accept an order of 5,000 cells."""
    refused = approve(client, quantity=5000)
    assert refused.status_code == 422
    assert "only 2 qualify needs a reason (POL-3.1)" in refused.json()["detail"]
    assert approve(client, quantity=5000, few_suppliers_reason="Urgent").status_code == 204
    assert event(client)["rfq"]["few_suppliers_reason"] == "Urgent"
    assert shortlist(client, ["solenne-cellules"]).status_code == 422
    both = ["solenne-cellules", "redwater-power"]
    assert shortlist(client, both, attempt=2).status_code == 204
    assert len(sim.received) == 2

    nobody = approve(client, "evt-003", TOMAS, few_suppliers_reason="Urgent", quantity=1)
    assert "No supplier qualifies" in nobody.json()["detail"]


@pytest.mark.parametrize(
    "changes",
    [
        {"floor_unit_price_usd": "0"},
        {"floor_unit_price_usd": "2.93"},
        {"target_cost_per_unit_usd": "3.33"},
        {"budget_usd": "0"},
        {"quantity": 0},
        {"required_certifications": []},
        {"payment_terms_days": 15},
        {"delivery_by": "2027-01-25"},
    ],
)
def test_a_correction_that_breaks_a_rule_is_refused(
    client: TestClient, sim: AppStandIn, changes: dict[str, Any]
) -> None:
    refused = approve(client, **changes)
    assert refused.status_code == 422
    assert "POL-" in refused.json()["detail"]
    assert sim.received == []


def test_a_reason_that_did_not_apply_is_not_recorded(client: TestClient, sim: AppStandIn) -> None:
    approve(client, few_suppliers_reason="An old list")
    assert event(client)["rfq"]["few_suppliers_reason"] is None


def test_candidates_are_listed_before_any_certification_is_named(client: TestClient) -> None:
    assert len(candidates(client, required_certifications=[])) == 5
