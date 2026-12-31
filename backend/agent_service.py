"""The one way to the buyer agents, one function for each operation."""

import os

from backend.runtime_calls import invoke

LOCAL_ADDRESS = "http://127.0.0.1:8080"


def resume_thread(negotiation_id: str) -> None:
    """Ask the agents to carry on with a negotiation. Asking again does no harm."""
    address = os.environ.get("BUYER_AGENTS_URL", LOCAL_ADDRESS)
    invoke(address, {"operation": "resume_thread", "negotiation_id": negotiation_id})
