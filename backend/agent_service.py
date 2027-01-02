"""The one way to the buyer agents, one function for each operation."""

import os

from backend.runtime_calls import invoke

LOCAL_ADDRESS = "http://127.0.0.1:8080"


def resume_event(run_id: str) -> None:
    """Ask the agents to carry on with an event. Asking again does no harm."""
    _ask({"operation": "resume_event", "run_id": run_id})


def resume_thread(negotiation_id: str) -> None:
    """Ask the agents to carry on with a negotiation. Asking again does no harm."""
    _ask({"operation": "resume_thread", "negotiation_id": negotiation_id})


def resume_review(review_id: str) -> None:
    """Ask the agents to carry on with the review of an award. Asking again does no harm."""
    _ask({"operation": "resume_review", "review_id": review_id})


def _ask(request: dict[str, str]) -> None:
    """Send a request to the agents."""
    invoke(os.environ.get("BUYER_AGENTS_URL", LOCAL_ADDRESS), request)
