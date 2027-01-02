"""Reviews of an award in tests, and a stand-in for the specialists."""

from typing import Any

from httpx2 import Response
from sqlalchemy import select

from backend.tables import reviews
from backend.tests.analyzing import HANBIT, KESTREL, MIZUHO, Analyst
from backend.tests.approvals import AGENT_KEY
from backend.tests.sign_in import MAYA, signed_in

# Mizuho first by 1.6% on total cost
CLOSE_CALL = {KESTREL: ("2.62", "FOB"), MIZUHO: ("3.25", "CIF"), HANBIT: None}


def says(**changes: Any) -> dict[str, Any]:
    """Return a turn that finds something, with any changes."""
    nothing = {"finding": "It holds up.", "citations": [], "handover": None, "conclusion": None}
    return nothing | changes


def hands_to(specialist: str, question: str = "What do you think?") -> dict[str, Any]:
    """Return a turn that hands over."""
    return says(handover={"to": specialist, "question": question})


def concludes(supplier_id: str | None = MIZUHO, **changes: Any) -> dict[str, Any]:
    """Return a turn that concludes, with any changes to its conclusion."""
    view = {
        "supplier_id": supplier_id,
        "view": "It costs least.",
        "would_change_it": "More defects.",
        "disagreements": "",
    }
    return says(conclusion=view | changes)


class Specialists:
    """Calls the agents' operations on the review of evt-001's award."""

    def __init__(self, analyst: Analyst) -> None:
        """Work on the event's review."""
        self.client = analyst.client
        with analyst.engine.connect() as connection:
            self.review_id = connection.execute(select(reviews.c.id)).scalar_one()

    def work(self) -> dict[str, Any]:
        """Return the turn to take."""
        path = f"/api/agent/reviews/{self.review_id}"
        return self.client.get(path, headers={"X-API-Key": AGENT_KEY}).json()

    def may_ask(self) -> bool:
        """Return whether the specialist may ask its model."""
        return self.tell("ask").json()["may_ask"]

    def take(self, work: dict[str, Any], attempt: int = 1, **turn: int) -> Response:
        """Take the current turn, or another one."""
        now = self.work()
        body = {"turn": now["turn"], "run": now["run"], "attempt": attempt, "work": work}
        return self.tell("turns", body | turn)

    def stop(self, reason: str = "It failed 3 times.") -> Response:
        """Give up on the current turn."""
        now = self.work()
        return self.tell("stop", {"turn": now["turn"], "run": now["run"], "reason": reason})

    def tell(self, operation: str, body: dict[str, Any] | None = None) -> Response:
        """Send something to one of the operations."""
        path = f"/api/agent/reviews/{self.review_id}/{operation}"
        return self.client.post(path, json=body, headers={"X-API-Key": AGENT_KEY})


def recommend_and_ask(analyst: Analyst) -> None:
    """Recommend the first offer, and ask for a review of it."""
    assert analyst.recommend(MIZUHO).status_code == 204
    assert ask(analyst).status_code == 204


def ask(analyst: Analyst, email: str = MAYA, operation: str = "") -> Response:
    """Ask for a review of evt-001's award, or for one that stopped to try again."""
    path = f"/api/events/evt-001/review{operation}"
    return analyst.client.post(path, headers=signed_in(email))
