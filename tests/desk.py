"""The whole Sourcing Desk in one process, moved on by hand."""

from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from agents import work
from agents.tests.open_router import OpenRouterStandIn, counteroffer, decision
from backend.heartbeat import beat
from backend.tables import model_calls, threads
from backend.tests.approvals import THREE_CELL_SUPPLIERS, approve, event
from backend.tests.apps import AppStandIns
from backend.tests.real_time import RealTime
from backend.tests.sign_in import MAYA, TOMAS, signed_in
from backend.tests.supplier_sim import WEBHOOK, signed
from supplier_sim.conversation import DeliverMessage
from supplier_sim.scripted import reply_to

MANAGERS = {"evt-001": MAYA, "evt-006": TOMAS}
INVITED = {
    "evt-001": THREE_CELL_SUPPLIERS,
    "evt-006": ["tianhe-drive", "formosa-torque", "ardent-motors"],
}
LAST_ROUND = 6


class Killed(BaseException):
    """The process died here."""


class Desk:
    """Every part, joined up. Time passes only in `pass_time`."""

    def __init__(
        self,
        client: TestClient,
        apps: AppStandIns,
        engine: Engine,
        real_time: RealTime,
        open_router: OpenRouterStandIn,
    ) -> None:
        """Join the parts."""
        self.client = client
        self.apps = apps
        self.engine = engine
        self.real_time = real_time
        self.open_router = open_router
        self.event_id = "evt-001"
        self.thread_id = 0
        apps.sim.on_receipt = self.supplier_answers
        apps.agents.on_receipt = lambda asked: work.carry_on(asked["negotiation_id"])

    def supplier_answers(self, message: dict[str, Any]) -> None:
        """Answer a message as the scripted Supplier Sim does."""
        body = reply_to(DeliverMessage.model_validate(message)).model_dump_json().encode()
        self.client.post(WEBHOOK, content=body, headers=signed(body))

    def start(self, event_id: str, supplier_id: str) -> None:
        """Send an event's RFQ, let the quotes arrive, and start a negotiation."""
        self.event_id = event_id
        manager = MANAGERS[event_id]
        assert approve(self.client, INVITED[event_id], event_id, manager).status_code == 204
        self.pass_time()
        found = event(self.client, event_id)["threads"]
        self.thread_id = next(t["id"] for t in found if t["supplier_id"] == supplier_id)
        self.manager_presses("negotiation")

    def manager_presses(self, button: str) -> None:
        """Start the negotiation, or try again."""
        path = f"/api/threads/{self.thread_id}/{button}"
        pressed = self.client.post(path, headers=signed_in(MANAGERS[self.event_id]))
        assert pressed.status_code == 204, pressed.text

    def pass_time(self) -> None:
        """Let a minute go by, which lets in the next reply on the event that is due."""
        self.real_time.pass_by(minutes=1)
        beat(self.engine)

    def run(self) -> dict[str, Any]:
        """Let time pass until the negotiation ends or stops."""
        for _ in range(4 * LAST_ROUND):
            if self.thread()["status"] not in ("negotiating", "waiting_for_supplier"):
                return self.thread()
            self.pass_time()
        raise AssertionError("The negotiation never ended")

    def thread(self) -> dict[str, Any]:
        """Return the thread as people see it."""
        found = event(self.client, self.event_id)["threads"]
        return next(t for t in found if t["id"] == self.thread_id)

    def calls_recorded(self) -> int:
        """Return how many model calls have their cost recorded."""
        with self.engine.connect() as connection:
            return len(connection.execute(select(model_calls)).all())

    def saved(self) -> dict[str, Any]:
        """Return the thread as it is recorded."""
        query = select(threads).where(threads.c.id == self.thread_id)
        with self.engine.connect() as connection:
            return dict(connection.execute(query).mappings().one())


def restart() -> None:
    """Give the agents a new graph, which knows only what was saved."""
    work.get_graph.cache_clear()


def steady_buyer(document: dict[str, Any], final_from: int = 4) -> dict[str, Any]:
    """Play a model that raises its offer a little each round, then takes or leaves the last."""
    known = document["negotiation"]
    limit = Decimal(known["targets"]["walk_away_unit_price"])
    asked = Decimal(known["messages"][-1]["offer"]["unit_price"])
    if known["round"] >= final_from and asked <= limit:
        return decision("final_offer")
    if known["round"] == known["last_round"]:
        return decision("walk_away")
    price = limit * (Decimal("0.80") + Decimal("0.02") * known["round"])
    return counteroffer(str(price.quantize(Decimal("0.01"))))


def rounds(thread: dict[str, Any]) -> list[tuple[int, str]]:
    """Return who spoke in each round, in order."""
    return [(m["round"], m["sender"]) for m in thread["messages"]]


def every_round_to(last: int) -> list[tuple[int, str]]:
    """Return a message from us and an answer to it, in every round."""
    return [(r, sender) for r in range(1, last + 1) for sender in ("voltway", "supplier")]
