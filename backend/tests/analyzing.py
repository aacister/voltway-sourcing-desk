"""Events whose negotiations are over, in tests, and a stand-in for the analyst."""

import json
from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine

from backend.heartbeat import beat
from backend.tests.approvals import THREE_CELL_SUPPLIERS, event, send_rfq
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import FINAL_OFFER, WALK_AWAY, Negotiator
from backend.tests.planning import Planner
from backend.tests.real_time import RealTime
from backend.tests.sign_in import HELEN, signed_in
from backend.tests.supplier_sim import WEBHOOK, reply_to, signed

KESTREL, HANBIT, MIZUHO = THREE_CELL_SUPPLIERS
# The two worked examples in docs/PLAN_PIPELINE.md, and a supplier that is out of reach
WORKED_EXAMPLES = {KESTREL: ("2.62", "FOB"), MIZUHO: ("2.95", "CIF"), HANBIT: None}

WALK_AWAY_COST = "3.50"  # Above evt-001's own, so that both examples are within it


class Analyst:
    """Takes evt-001 to the end of its negotiations, then calls the analyst's operations."""

    def __init__(
        self, client: TestClient, sim: AppStandIn, engine: Engine, real_time: RealTime
    ) -> None:
        """Approve the RFQ and have all three suppliers quote."""
        self.client = client
        self.sim = sim
        self.engine = engine
        self.real_time = real_time
        send_rfq(client, THREE_CELL_SUPPLIERS, walk_away_cost_per_unit_usd=WALK_AWAY_COST)

    def finish(self, offers: dict[str, tuple[str, str] | None], last: str = MIZUHO) -> None:
        """Take each supplier's price and delivery term as final, or walk away. One goes last."""
        for message in self.sim.received:
            price, incoterm = offers[message["supplier_id"]] or ("3.50", "FOB")
            reply = json.loads(reply_to(message["thread_id"], price))
            reply["offer"] |= {"incoterm": incoterm, "payment_terms_days": 45}
            body = json.dumps(reply).encode()
            self.client.post(WEBHOOK, content=body, headers=signed(body))
        self.real_time.pass_by(minutes=1)
        beat(self.engine)
        for supplier_id in sorted(offers, key=lambda s: s == last):
            move = FINAL_OFFER if offers[supplier_id] else WALK_AWAY
            moved = Negotiator(self.client, self.engine, supplier_id).move(1, move)
            assert moved.status_code == 204, moved.text

    def knows(self) -> dict[str, Any]:
        """Return the analyst's input."""
        return Planner(self.client, self.engine, "evt-001").work()["known"]

    def recommend(
        self,
        supplier_id: str | None,
        explanation: str = "It is the best.",
        citations: tuple[str, ...] = ("POL-6.2",),
        attempt: int = 1,
    ) -> Response:
        """Submit a recommendation."""
        agents = Planner(self.client, self.engine, "evt-001")
        made = {
            "supplier_id": supplier_id,
            "explanation": explanation,
            "citations": list(citations),
        }
        body = {"turn": agents.work()["turn"], "attempt": attempt, "recommendation": made}
        return agents.tell("recommendation", body)

    def award(self, supplier_id: str, email: str = HELEN, **reasons: str | None) -> Response:
        """Award the event to a supplier."""
        body = {"supplier_id": supplier_id, "reason": None, "sole_source_reason": None} | reasons
        path = "/api/events/evt-001/award"
        return self.client.post(path, json=body, headers=signed_in(email))

    def event(self) -> dict[str, Any]:
        """Return the event as people see it."""
        return event(self.client)
