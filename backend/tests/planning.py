"""Starting events in tests, and a stand-in for the planner."""

from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, select

from backend.tables import events
from backend.tests.negotiating import AGENT_KEY
from backend.tests.sign_in import MAYA, signed_in

REQUEST = "20,000 21700 cells, please."


def start_event(
    client: TestClient, email: str = MAYA, category: str = "battery_cells", request: str = REQUEST
) -> Response:
    """Ask for something."""
    body = {"category": category, "request": request}
    return client.post("/api/events", json=body, headers=signed_in(email))


def draft(known: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Return an RFQ within every rule, with any changes."""
    today = date.fromisoformat(known["today"])
    rfq = {
        "kind": "draft",
        "title": "21700 cells",
        "product": "cell-21700",
        "specs": {"Capacity": "5,000 mAh"},
        "quantity": 20000,
        "required_certifications": ["UN 38.3"],
        "ship_to": "Columbus, Ohio, US",
        "delivery_by": str(today + timedelta(days=150)),
        "quote_deadline": str(today + timedelta(days=14)),
        "payment_terms_days": 45,
        "citations": ["SPEC-01", "POL-2.3"],
    }
    return rfq | changes


class Planner:
    """Calls the agents' operations on one event."""

    def __init__(self, client: TestClient, engine: Engine, event_id: str) -> None:
        """Work on an event."""
        self.client = client
        self.event_id = event_id
        with engine.connect() as connection:
            query = select(events.c.run_id).where(events.c.id == event_id)
            self.run_id = connection.execute(query).scalar_one()

    def work(self) -> dict[str, Any]:
        """Return what there is to do."""
        return self.client.get(self._path(), headers={"X-API-Key": AGENT_KEY}).json()

    def submit(self, plan: dict[str, Any], turn: int = 1, attempt: int = 1) -> Response:
        """Submit an RFQ or a question."""
        return self.tell("rfq", {"turn": turn, "attempt": attempt, "plan": plan})

    def tell(self, operation: str, body: dict[str, Any]) -> Response:
        """Send something to one of the operations."""
        path = self._path(f"/{operation}")
        return self.client.post(path, json=body, headers={"X-API-Key": AGENT_KEY})

    def _path(self, operation: str = "") -> str:
        """Return an operation's address."""
        return f"/api/agent/runs/{self.run_id}{operation}"
