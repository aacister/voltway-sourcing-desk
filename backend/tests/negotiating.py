"""Negotiating in tests: a stand-in for the agents, and quotes for them to work on."""

from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, select

from backend.heartbeat import beat
from backend.tables import threads
from backend.tests.approvals import THREE_CELL_SUPPLIERS, approve, event
from backend.tests.apps import AppStandIn
from backend.tests.real_time import RealTime
from backend.tests.sign_in import MAYA, signed_in
from backend.tests.supplier_sim import answer_all

AGENT_KEY = "agent-key"
KESTREL = "kestrel-cells"
WALK_AWAY = {"kind": "walk_away"}
FINAL_OFFER = {"kind": "final_offer"}


def counteroffer(**changes: Any) -> dict[str, Any]:
    """Return a counteroffer within every rule, with any changes."""
    offer = {
        "kind": "counteroffer",
        "text": "Lithium has eased.",
        "unit_price": "2.50",
        "incoterm": "FOB",
        "lead_time_days": 45,
        "payment_terms_days": 45,
    }
    return offer | changes


class Negotiator:
    """Calls the agents' operations on one negotiation."""

    def __init__(self, client: TestClient, engine: Engine, supplier_id: str = KESTREL) -> None:
        """Work on the negotiation with a supplier on evt-001."""
        self.client = client
        self.thread_id = thread_with(client, supplier_id)
        query = select(threads.c.negotiation_id).where(threads.c.id == self.thread_id)
        with engine.connect() as connection:
            self.negotiation_id = connection.execute(query).scalar_one()
        self.headers = {"X-API-Key": AGENT_KEY}

    def knows(self) -> dict[str, Any]:
        """Return the negotiator's input."""
        return self.client.get(self._path(), headers=self.headers).json()

    def move(self, answered: int, decision: dict[str, Any], attempt: int = 1) -> Response:
        """Make a move after a round's answer."""
        move = {"round": answered, "attempt": attempt, "reason": "Private.", "decision": decision}
        return self.tell("moves", move)

    def tell(self, operation: str, body: dict[str, Any]) -> Response:
        """Send something to one of the operations."""
        return self.client.post(self._path(f"/{operation}"), json=body, headers=self.headers)

    def thread(self) -> dict[str, Any]:
        """Return the thread as people see it."""
        return next(t for t in event(self.client)["threads"] if t["id"] == self.thread_id)

    def _path(self, operation: str = "") -> str:
        """Return an operation's address."""
        return f"/api/agent/negotiations/{self.negotiation_id}{operation}"


def quote_all(client: TestClient, sim: AppStandIn, engine: Engine, real_time: RealTime) -> None:
    """Approve evt-001's RFQ, and let every quote arrive, which starts each negotiation."""
    approve(client, THREE_CELL_SUPPLIERS)
    answer_all(client, sim)
    real_time.pass_by(minutes=1)
    beat(engine)


def leave_only_kestrel(client: TestClient, engine: Engine) -> Negotiator:
    """Walk away from the others, whose turns would hold the clock back. Return Kestrel's."""
    for other in THREE_CELL_SUPPLIERS[1:]:
        Negotiator(client, engine, other).move(1, WALK_AWAY)
    return Negotiator(client, engine)


def thread_with(client: TestClient, supplier_id: str) -> int:
    """Return the thread with a supplier on evt-001."""
    return next(t["id"] for t in event(client)["threads"] if t["supplier_id"] == supplier_id)


def try_again(client: TestClient, supplier_id: str = KESTREL, email: str = MAYA) -> Response:
    """Ask a stopped negotiation to carry on."""
    path = f"/api/threads/{thread_with(client, supplier_id)}/try-again"
    return client.post(path, headers=signed_in(email))
