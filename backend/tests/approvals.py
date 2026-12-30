"""Approving RFQs in tests."""

from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response

from backend.tests.sign_in import MAYA, signed_in

THREE_CELL_SUPPLIERS = ["kestrel-cells", "hanbit-energy", "mizuho-ridge-cells"]


def approve(
    client: TestClient,
    supplier_ids: list[str],
    event_id: str = "evt-001",
    email: str = MAYA,
    risk_reason: str | None = None,
) -> Response:
    """Approve an event's RFQ for some suppliers."""
    invitations = [{"supplier_id": s, "risk_reason": risk_reason} for s in supplier_ids]
    return client.post(
        f"/api/events/{event_id}/approve-rfq",
        json={"invitations": invitations},
        headers=signed_in(email),
    )


def event(client: TestClient, event_id: str = "evt-001") -> dict[str, Any]:
    """Return an event as the API gives it."""
    return client.get(f"/api/events/{event_id}", headers=signed_in()).json()
