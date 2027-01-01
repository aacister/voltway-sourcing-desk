"""Approving RFQs in tests."""

from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response

from backend.tests.sign_in import MAYA, signed_in

THREE_CELL_SUPPLIERS = ["kestrel-cells", "hanbit-energy", "mizuho-ridge-cells"]


TERMS = (
    "specs",
    "quantity",
    "required_certifications",
    "ship_to",
    "delivery_by",
    "quote_deadline",
    "payment_terms_days",
)
PRICES = (
    "budget_usd",
    "target_unit_price_usd",
    "walk_away_unit_price_usd",
    "floor_unit_price_usd",
)


def approve(
    client: TestClient,
    supplier_ids: list[str],
    event_id: str = "evt-001",
    email: str = MAYA,
    risk_reason: str | None = None,
    few_suppliers_reason: str | None = None,
    **corrected: Any,
) -> Response:
    """Approve an event's RFQ and prices for some suppliers, with any terms or prices corrected."""
    shown = event(client, event_id)
    body = {
        "terms": {name: corrected.get(name, shown["rfq"][name]) for name in TERMS},
        "prices": {name: corrected.get(name, shown[name]) for name in PRICES},
        "few_suppliers_reason": few_suppliers_reason,
        "invitations": [{"supplier_id": s, "risk_reason": risk_reason} for s in supplier_ids],
    }
    return client.post(f"/api/events/{event_id}/approve-rfq", json=body, headers=signed_in(email))


def candidates(
    client: TestClient, event_id: str = "evt-001", **corrected: Any
) -> list[dict[str, Any]]:
    """Return the suppliers in an event's category, with why any may not be invited."""
    names = ("quantity", "required_certifications", "delivery_by", "quote_deadline")
    rfq = event(client, event_id)["rfq"]
    asked = {name: corrected.get(name, rfq[name]) for name in names}
    path = f"/api/events/{event_id}/candidates"
    return client.get(path, params=asked, headers=signed_in()).json()


def event(client: TestClient, event_id: str = "evt-001") -> dict[str, Any]:
    """Return an event as the API gives it."""
    return client.get(f"/api/events/{event_id}", headers=signed_in()).json()
