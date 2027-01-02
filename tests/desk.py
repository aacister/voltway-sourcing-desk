"""The whole Sourcing Desk in one process, moved on by hand."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableConfig
from sqlalchemy import Engine, select, update

from agents import api, checkpoints, event_work, graph, review_work, work
from agents.tests.open_router import OpenRouterStandIn
from backend.evaluation_steps import advance
from backend.heartbeat import beat
from backend.tables import model_calls, suppliers, threads
from backend.tests.approvals import THREE_CELL_SUPPLIERS, event, send_rfq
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

# Where a role's step can die, before or after doing it, and how often its model is then asked
DYING_POINTS = [
    ("get_event_work", False, 1),
    ("get_event_work", True, 1),
    ("decide", False, 1),
    ("decide", True, 2),  # The answer was lost with the process
    ("record_event_call", False, 1),
    ("record_event_call", True, 1),
    ("submit", False, 1),
    ("submit", True, 1),
]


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
        self.only_supplier_id: str | None = None  # None lets every supplier answer
        apps.sim.on_receipt = self.supplier_answers
        apps.agents.on_receipt = self.agents_work

    def agents_work(self, asked: dict[str, Any]) -> None:
        """Take the turn that the backend asks for, as the agents' app does."""
        if asked["operation"] == "resume_event":
            event_work.carry_on_event(asked["run_id"])
        elif asked["operation"] == "resume_review":
            review_work.carry_on_review(asked["review_id"])
        else:
            work.carry_on(asked["negotiation_id"])

    def supplier_answers(self, message: dict[str, Any]) -> None:
        """Answer a message as the scripted Supplier Sim does, unless its supplier is silent."""
        if self.only_supplier_id in (None, message["supplier_id"]):
            body = reply_to(DeliverMessage.model_validate(message)).model_dump_json().encode()
            self.client.post(WEBHOOK, content=body, headers=signed(body))

    def start(self, event_id: str, supplier_id: str) -> None:
        """Send an event's RFQ, and let in the quote of the one supplier that ever answers.

        The agents haven't taken their turn yet. The next beat asks them to.
        """
        self.only_supplier_id = supplier_id
        take_turns = self.apps.agents.on_receipt
        self.apps.agents.on_receipt = lambda _: None
        self.send_rfq(event_id)
        self._block_the_others()
        self.pass_time()
        self.watch(supplier_id)
        self.apps.agents.on_receipt = take_turns
        self.real_time.pass_by(seconds=11)

    def _block_the_others(self) -> None:
        """Leave their messages unanswered for good, which a clock wouldn't otherwise run past."""
        others = update(suppliers).where(suppliers.c.id != self.only_supplier_id)
        with self.engine.begin() as connection:
            connection.execute(others.values(status="blocked"))

    def send_rfq(self, event_id: str) -> None:
        """Approve an event's RFQ for the suppliers it invites."""
        self.event_id = event_id
        manager = MANAGERS[event_id]
        assert send_rfq(self.client, INVITED[event_id], event_id, manager).status_code == 204

    def watch(self, supplier_id: str) -> None:
        """Turn to the negotiation with a supplier."""
        found = event(self.client, self.event_id)["threads"]
        self.thread_id = next(t["id"] for t in found if t["supplier_id"] == supplier_id)

    def try_again(self) -> None:
        """Press the manager's button on a negotiation that stopped."""
        path = f"/api/threads/{self.thread_id}/try-again"
        pressed = self.client.post(path, headers=signed_in(MANAGERS[self.event_id]))
        assert pressed.status_code == 204, pressed.text

    def leave_out(self, reason: str) -> None:
        """Finish the event without this supplier."""
        path = f"/api/threads/{self.thread_id}/leave-out"
        headers = signed_in(MANAGERS[self.event_id])
        pressed = self.client.post(path, json={"reason": reason}, headers=headers)
        assert pressed.status_code == 204, pressed.text

    def pass_time(self) -> None:
        """Let a minute go by, which lets in the next reply on the event that is due."""
        self.real_time.pass_by(minutes=1)
        beat(self.engine)
        advance(self.engine)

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

    def record(self) -> dict[str, Any]:
        """Return the negotiation as people follow it."""
        found = event(self.client, self.event_id)["negotiations"]
        return next(n for n in found if n["thread_id"] == self.thread_id)

    def calls_recorded(self) -> int:
        """Return how many model calls have their cost recorded."""
        with self.engine.connect() as connection:
            return len(connection.execute(select(model_calls)).all())

    def saved(self) -> dict[str, Any]:
        """Return the thread as it is recorded."""
        query = select(threads).where(threads.c.id == self.thread_id)
        with self.engine.connect() as connection:
            return dict(connection.execute(query).mappings().one())


def saved_state(negotiation_id: str) -> str:
    """Return everything that the graph ever saved about a negotiation."""
    config: RunnableConfig = {"configurable": {"thread_id": negotiation_id}}
    history = work.get_graph().get_state_history(config)
    return str([(saved.values, saved.next, saved.interrupts) for saved in history])


def restart() -> None:
    """Give the agents a new graph, which knows only what was saved."""
    work.get_graph.cache_clear()
    event_work.get_graph.cache_clear()
    review_work.get_graph.cache_clear()
    checkpoints._open.cache_clear()


def die_once(monkeypatch: pytest.MonkeyPatch, step: str, at: str, after: bool) -> None:
    """Kill the process the first time the agents do something, before or after it is done."""
    how = graph.ROLES[step]
    is_role_s = at in ("decide", "submit")
    real = getattr(how if is_role_s else api, at)
    died: list[str] = []

    def dies_once(*args: Any) -> Any:
        result = real(*args) if died or after else None
        if not died:
            died.append(at)
            raise Killed
        return result

    if is_role_s:
        monkeypatch.setitem(graph.ROLES, step, how._replace(**{at: dies_once}))
    else:
        monkeypatch.setattr(api, at, dies_once)
    restart()


def rounds(thread: dict[str, Any]) -> list[tuple[int, str]]:
    """Return who spoke in each round, in order."""
    return [(m["round"], m["sender"]) for m in thread["messages"]]


def every_round_to(last: int) -> list[tuple[int, str]]:
    """Return a message from us and an answer to it, in every round."""
    return [(r, sender) for r in range(1, last + 1) for sender in ("voltway", "supplier")]
