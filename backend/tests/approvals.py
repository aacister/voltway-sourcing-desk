"""Approving RFQs and sending them to suppliers, in tests."""

from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select

from backend.dependencies import get_engine
from backend.main import app
from backend.tables import events
from backend.tests.sign_in import MAYA, signed_in

AGENT_KEY = "agent-key"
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
    "target_cost_per_unit_usd",
    "walk_away_cost_per_unit_usd",
    "floor_unit_price_usd",
)


def approve(
    client: TestClient,
    event_id: str = "evt-001",
    email: str = MAYA,
    few_suppliers_reason: str | None = None,
    **corrected: Any,
) -> Response:
    """Approve an event's RFQ and prices, with any terms or prices corrected."""
    shown = event(client, event_id)
    body = {
        "terms": {name: corrected.get(name, shown["rfq"][name]) for name in TERMS},
        "prices": {name: corrected.get(name, shown[name]) for name in PRICES},
        "few_suppliers_reason": few_suppliers_reason,
    }
    return client.post(f"/api/events/{event_id}/approve-rfq", json=body, headers=signed_in(email))


def send_rfq(
    client: TestClient,
    supplier_ids: list[str],
    event_id: str = "evt-001",
    email: str = MAYA,
    **approval: Any,
) -> Response:
    """Approve an event's RFQ, and have the scout send it to some suppliers."""
    approved = approve(client, event_id, email, **approval)
    return shortlist(client, supplier_ids, event_id) if approved.is_success else approved


def shortlist(
    client: TestClient,
    chosen: list[str],
    event_id: str = "evt-001",
    reason: str = "Good ratings.",
    attempt: int = 1,
) -> Response:
    """Submit a shortlist as the scout, with the same reason for every supplier that qualifies."""
    with app.dependency_overrides[get_engine]().connect() as connection:
        query = select(events.c.run_id, events.c.turn).where(events.c.id == event_id)
        run_id, turn = connection.execute(query).one()
    path, key = f"/api/agent/runs/{run_id}", {"X-API-Key": AGENT_KEY}
    known = client.get(path, headers=key).json()["known"]
    qualifying = [s["supplier_id"] for s in known.get("suppliers", [])]
    left_out = [s for s in qualifying if s not in chosen]
    choices = [
        {"supplier_id": supplier_id, "is_chosen": supplier_id in chosen, "reason": reason}
        for supplier_id in [*chosen, *left_out]
    ]
    body = {"turn": turn, "attempt": attempt, "shortlist": {"choices": choices}}
    return client.post(f"{path}/shortlist", json=body, headers=key)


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
