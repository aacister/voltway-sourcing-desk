"""The backend's operations for the agents, one function for each."""

from typing import Any

from httpx2 import Response, TransportError, codes
from pydantic import BaseModel

from agents import connection

NEGOTIATIONS = "/api/agent/negotiations"


class BackendUnavailable(Exception):
    """The backend can't be reached or is failing. It asks again when it is back."""


class Negotiation(BaseModel):
    """What the code needs of a negotiation, and everything the negotiator may know of it."""

    event_id: str
    supplier_name: str
    round: int
    is_negotiators_turn: bool
    known: dict[str, Any]


class Refusal(BaseModel):
    """The rules a move broke, and whether that stopped the negotiation."""

    detail: str
    is_stopped: bool


def get_negotiation(negotiation_id: str) -> Negotiation:
    """Return a negotiation as it stands."""
    known = _send("GET", negotiation_id).raise_for_status().json()
    return Negotiation.model_validate({**known, "known": known})


def make_move(
    negotiation_id: str, answered_round: int, attempt: int, move: dict[str, Any]
) -> Refusal | None:
    """Make a move after a round's answer. The same attempt again changes nothing."""
    body = {"round": answered_round, "attempt": attempt, **move}
    reply = _send("POST", f"{negotiation_id}/moves", body)
    if reply.status_code == codes.UNPROCESSABLE_CONTENT:
        return Refusal.model_validate_json(reply.content)
    reply.raise_for_status()
    return None


def record_stop(negotiation_id: str, answered_round: int, reason: str) -> None:
    """Stop a negotiation in this round, until the category manager lets it carry on."""
    body = {"round": answered_round, "reason": reason}
    _send("POST", f"{negotiation_id}/stop", body).raise_for_status()


def record_model_call(negotiation_id: str, call: dict[str, Any]) -> None:
    """Record what a model call used, as `ModelCall` holds it. The same call again is ignored."""
    _send("POST", f"{negotiation_id}/model-calls", call).raise_for_status()


def _send(method: str, path: str, body: dict[str, Any] | None = None) -> Response:
    """Send a request about one negotiation."""
    try:
        reply = connection.client().request(method, f"{NEGOTIATIONS}/{path}", json=body)
    except TransportError as error:
        raise BackendUnavailable from error
    if reply.is_server_error:
        raise BackendUnavailable(reply)
    return reply
