"""Tests of reading events and their candidate suppliers."""

from fastapi.testclient import TestClient

from backend.tests.approvals import candidates
from backend.tests.sign_in import signed_in


def test_events_are_listed_in_the_order_they_open(client: TestClient) -> None:
    listed = client.get("/api/events", headers=signed_in()).json()
    assert [e["id"] for e in listed] == [
        "evt-001",
        "evt-004",
        "evt-002",
        "evt-005",
        "evt-003",
        "evt-006",
    ]
    assert {e["status"] for e in listed} == {"waiting_for_rfq_approval"}
    assert listed[0]["manager_name"] == "Maya Lindqvist"
    assert listed[0]["budget_usd"] == "1034516.61"
    assert listed[0]["quantity"] == 300000


def test_an_event_comes_with_its_rfq(client: TestClient) -> None:
    event = client.get("/api/events/evt-001", headers=signed_in()).json()
    assert event["walk_away_cost_per_unit_usd"] == "3.32"
    assert event["rfq"]["quote_deadline"] == "2027-01-25"
    assert event["rfq"]["specs"]["capacity_mah"] == 5000
    assert event["rfq"]["approved_by"] is None


def test_cell_suppliers_all_qualify(client: TestClient) -> None:
    found = candidates(client)
    assert len(found) == 5
    assert all(c["refusals"] == [] for c in found)
    risky = [c["supplier"]["id"] for c in found if c["needs_risk_reason"]]
    assert risky == ["redwater-power"]


def test_a_blocked_supplier_does_not_qualify(client: TestClient) -> None:
    found = candidates(client, "evt-003")
    refused = {c["supplier"]["id"]: [r["section"] for r in c["refusals"]] for c in found}
    assert len(refused) == 5
    assert refused.pop("pearl-delta-frames") == ["POL-3.3", "POL-2.3"]
    assert not any(refused.values())


def test_unknown_events_are_not_found(client: TestClient) -> None:
    for path in ("/api/events/evt-999", "/api/events/evt-999/candidates"):
        assert client.get(path, headers=signed_in()).status_code == 404
