"""Tests of reading suppliers."""

from decimal import Decimal

from fastapi.testclient import TestClient

from backend.tests.sign_in import signed_in


def test_suppliers_are_listed_by_category_and_name(client: TestClient) -> None:
    listed = client.get("/api/suppliers", headers=signed_in()).json()
    assert len(listed) == 25
    assert listed == sorted(listed, key=lambda s: (s["category"], s["name"]))
    assert [s["name"] for s in listed if s["status"] == "blocked"] == ["Pearl Delta Frames"]


def test_a_profile_shows_our_history(client: TestClient) -> None:
    profile = client.get("/api/suppliers/redwater-power", headers=signed_in()).json()
    assert profile["supplier"]["defect_rate_pct"] == "1.10"
    assert profile["order_count"] == 66
    assert Decimal(profile["late_pct"]).quantize(Decimal(1)) == 78
    assert profile["rejected_pct"] == "1.09"
    assert [y["year"] for y in profile["spend"]] == [2024, 2025, 2026]
    assert len(profile["recent_orders"]) == 10
    newest_first = sorted((o["ordered_on"] for o in profile["recent_orders"]), reverse=True)
    assert [o["ordered_on"] for o in profile["recent_orders"]] == newest_first


def test_unknown_suppliers_are_not_found(client: TestClient) -> None:
    assert client.get("/api/suppliers/nobody", headers=signed_in()).status_code == 404
