"""Tests of approving an RFQ and sending it to suppliers."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update

from backend.tables import suppliers
from backend.tests.approvals import THREE_CELL_SUPPLIERS, approve, candidates, event
from backend.tests.apps import AppStandIn
from backend.tests.sign_in import HELEN, TOMAS, signed_in

FRAMES = ["changhua-frameworks", "mekong-alloy"]


def test_an_approved_rfq_reaches_every_invited_supplier(
    client: TestClient, sim: AppStandIn
) -> None:
    assert approve(client, THREE_CELL_SUPPLIERS).status_code == 204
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
    refused = approve(client, THREE_CELL_SUPPLIERS)
    assert refused.status_code == 422
    assert "Needs 127 days to deliver, and has 126" in refused.json()["detail"]


def test_suppliers_are_told_nothing_confidential(client: TestClient, sim: AppStandIn) -> None:
    before = event(client)
    approve(client, THREE_CELL_SUPPLIERS)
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
            "offer",
        }
        assert message["offer"] is None
        sent = json.dumps(message)
        others = [n for s, n in names.items() if s != message["supplier_id"]]
        other_ids = [s for s in names if s != message["supplier_id"]]
        for secret in [*limits, *others, *other_ids, "budget", "target", "walk", "floor", "maya"]:
            assert secret not in sent, secret


def test_every_supplier_gets_the_same_rfq(client: TestClient, sim: AppStandIn) -> None:
    approve(client, THREE_CELL_SUPPLIERS)
    first, *others = [(m["text"], m["rfq"]) for m in sim.received]
    assert len(others) == 2
    assert all(other == first for other in others)
    assert first[1]["quote_deadline"] == "2027-01-25"
    assert "300,000 units of cell-21700" in first[0]


@pytest.mark.parametrize(
    ("event_id", "email", "invited", "section"),
    [
        ("evt-001", None, THREE_CELL_SUPPLIERS[:2], "POL-3.1"),
        ("evt-001", None, [*THREE_CELL_SUPPLIERS, "a", "b", "c"], "POL-3.1"),
        ("evt-001", None, [*THREE_CELL_SUPPLIERS, "kestrel-cells"], "POL-3.1"),
        ("evt-003", TOMAS, [*FRAMES, "pearl-delta-frames"], "POL-3.3"),
        ("evt-003", TOMAS, [*FRAMES, "ardent-motors"], "POL-3.2"),
        ("evt-003", TOMAS, [*FRAMES, "no-such-supplier"], "POL-3.2"),
        ("evt-001", None, [*THREE_CELL_SUPPLIERS, "redwater-power"], "POL-3.2"),
    ],
)
def test_the_policy_decides_who_may_be_invited(
    client: TestClient,
    sim: AppStandIn,
    event_id: str,
    email: str | None,
    invited: list[str],
    section: str,
) -> None:
    refused = approve(client, invited, event_id, **({"email": email} if email else {}))
    assert refused.status_code == 422
    assert section in refused.json()["detail"]
    after = event(client, event_id)
    assert (after["status"], after["threads"]) == ("waiting_for_rfq_approval", [])
    assert sim.received == []


@pytest.mark.parametrize(
    ("change", "section"),
    [({"min_order_quantity": 300001}, "POL-3.2"), ({"certifications": ["ISO 9001"]}, "POL-2.3")],
)
def test_a_supplier_must_accept_the_quantity_and_be_certified(
    client: TestClient, sim: AppStandIn, seeded: Engine, change: dict[str, object], section: str
) -> None:
    with seeded.begin() as connection:
        connection.execute(
            update(suppliers).where(suppliers.c.id == "kestrel-cells").values(change)
        )
    refused = approve(client, THREE_CELL_SUPPLIERS)
    assert refused.status_code == 422
    assert section in refused.json()["detail"]
    assert sim.received == []


def test_a_high_risk_supplier_needs_a_reason(client: TestClient, sim: AppStandIn) -> None:
    invited = [*THREE_CELL_SUPPLIERS[:2], "redwater-power"]
    assert approve(client, invited, risk_reason="  ").status_code == 422
    assert approve(client, invited, risk_reason=" A second source ").status_code == 204
    reasons = {t["supplier_id"]: t["risk_reason"] for t in event(client)["threads"]}
    assert reasons["redwater-power"] == "A second source"


@pytest.mark.parametrize("email", [TOMAS, HELEN])
def test_only_the_category_manager_approves(
    client: TestClient, sim: AppStandIn, email: str
) -> None:
    assert approve(client, THREE_CELL_SUPPLIERS, email=email).status_code == 403
    assert event(client)["status"] == "waiting_for_rfq_approval"
    assert sim.received == []


def test_an_rfq_is_approved_once(client: TestClient, sim: AppStandIn) -> None:
    assert approve(client, THREE_CELL_SUPPLIERS).status_code == 204
    again = approve(client, [*THREE_CELL_SUPPLIERS, "solenne-cellules"])
    assert again.status_code == 409
    assert len(event(client)["threads"]) == len(sim.received) == 3


def test_too_few_suppliers_need_a_reason_and_none_is_refused(
    client: TestClient, sim: AppStandIn, seeded: Engine
) -> None:
    """Only Solenne and Redwater accept an order of 5,000 cells."""
    both = ["solenne-cellules", "redwater-power"]
    why = {"risk_reason": "A second source", "quantity": 5000}
    refused = approve(client, both, **why)
    assert refused.status_code == 422
    assert "only 2 qualify needs a reason (POL-3.1)" in refused.json()["detail"]
    one = approve(client, both[:1], few_suppliers_reason="Urgent", **why)
    assert one.status_code == 422
    assert approve(client, both, few_suppliers_reason="Urgent", **why).status_code == 204
    assert event(client)["rfq"]["few_suppliers_reason"] == "Urgent"
    assert len(sim.received) == 2

    nobody = approve(client, FRAMES, "evt-003", TOMAS, few_suppliers_reason="Urgent", quantity=1)
    assert "No supplier qualifies" in nobody.json()["detail"]


@pytest.mark.parametrize(
    "changes",
    [
        {"floor_unit_price_usd": "0"},
        {"floor_unit_price_usd": "2.61"},
        {"target_unit_price_usd": "2.96"},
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
    refused = approve(client, THREE_CELL_SUPPLIERS, **changes)
    assert refused.status_code == 422
    assert "POL-" in refused.json()["detail"]
    assert sim.received == []


def test_a_reason_that_did_not_apply_is_not_recorded(client: TestClient, sim: AppStandIn) -> None:
    approve(client, THREE_CELL_SUPPLIERS, few_suppliers_reason="An old list")
    assert event(client)["rfq"]["few_suppliers_reason"] is None


def test_candidates_are_listed_before_any_certification_is_named(client: TestClient) -> None:
    assert len(candidates(client, required_certifications=[])) == 5
