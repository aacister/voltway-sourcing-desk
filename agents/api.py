"""The backend's operations for the agents, one function for each."""

from typing import Any

from httpx2 import Response, TransportError, codes
from pydantic import BaseModel

from agents import connection

NEGOTIATIONS = "/api/agent/negotiations"
RUNS = "/api/agent/runs"
REVIEWS = "/api/agent/reviews"


class BackendUnavailable(Exception):
    """The backend can't be reached or is failing. It asks again when it is back."""


class Negotiation(BaseModel):
    """What the code needs of a negotiation, and everything the negotiator may know of it."""

    event_id: str
    may_trace: bool
    supplier_name: str
    round: int
    is_negotiators_turn: bool
    known: dict[str, Any]


class Refusal(BaseModel):
    """The rules a move broke, and whether that stopped the negotiation."""

    detail: str
    is_stopped: bool


class EventWork(BaseModel):
    """What the agents are to do on an event, and what the role that does it may know."""

    event_id: str
    may_trace: bool
    title: str
    step: str
    turn: int
    is_agents_turn: bool
    known: dict[str, Any]


class Attempt(BaseModel):
    """Which try, in which of the agents' turns, a piece of work is."""

    turn: int
    attempt: int


class ReviewWork(BaseModel):
    """Whose turn it is in a review, and what that specialist may know."""

    event_id: str
    title: str
    turn: int
    run: int
    specialist: str
    is_agents_turn: bool
    known: dict[str, Any]


class ReviewTurn(BaseModel):
    """A turn of a review, and the run it is taken in."""

    turn: int
    run: int


def get_event_work(run_id: str) -> EventWork:
    """Return what the agents are to do on an event."""
    return EventWork.model_validate_json(_send("GET", f"{RUNS}/{run_id}").raise_for_status().text)


def submit_rfq(run_id: str, tried: Attempt, plan: dict[str, Any]) -> str | None:
    """Submit the planner's RFQ or question. Return the refusal if it breaks a rule."""
    made = plan["plan"]
    if "specs" in made:
        made = made | {"specs": {spec["name"]: spec["value"] for spec in made["specs"]}}
    return _submit(run_id, "rfq", tried, {"plan": made})


def submit_shortlist(run_id: str, tried: Attempt, shortlist: dict[str, Any]) -> str | None:
    """Submit the scout's shortlist, which sends the RFQ. Return the refusal if it breaks a rule."""
    return _submit(run_id, "shortlist", tried, {"shortlist": shortlist})


def stop_event_work(run_id: str, turn: int, reason: str) -> None:
    """Stop a turn on an event until the category manager tries again."""
    body = {"turn": turn, "reason": reason}
    _send("POST", f"{RUNS}/{run_id}/stop", body).raise_for_status()


def record_event_call(run_id: str, role: str, call: dict[str, Any]) -> None:
    """Record what a role's model call used. The same call again is ignored."""
    body = {"role": role, **call}
    _send("POST", f"{RUNS}/{run_id}/model-calls", body).raise_for_status()


def get_negotiation(negotiation_id: str) -> Negotiation:
    """Return a negotiation as it stands."""
    known = _send("GET", f"{NEGOTIATIONS}/{negotiation_id}").raise_for_status().json()
    may_trace = known.pop("may_trace")  # For our code alone, not the model
    return Negotiation.model_validate({**known, "may_trace": may_trace, "known": known})


def make_move(
    negotiation_id: str, answered_round: int, attempt: int, move: dict[str, Any]
) -> Refusal | None:
    """Make a move after a round's answer. The same attempt again changes nothing."""
    body = {"round": answered_round, "attempt": attempt, **move}
    reply = _send("POST", f"{NEGOTIATIONS}/{negotiation_id}/moves", body)
    if reply.status_code == codes.UNPROCESSABLE_CONTENT:
        return Refusal.model_validate_json(reply.content)
    reply.raise_for_status()
    return None


def record_stop(negotiation_id: str, answered_round: int, reason: str) -> None:
    """Stop a negotiation in this round, until the category manager lets it carry on."""
    body = {"round": answered_round, "reason": reason}
    _send("POST", f"{NEGOTIATIONS}/{negotiation_id}/stop", body).raise_for_status()


def record_model_call(negotiation_id: str, call: dict[str, Any]) -> None:
    """Record what a model call used, as `ModelCall` holds it. The same call again is ignored."""
    _send("POST", f"{NEGOTIATIONS}/{negotiation_id}/model-calls", call).raise_for_status()


def submit_recommendation(run_id: str, tried: Attempt, made: dict[str, Any]) -> str | None:
    """Submit the analyst's recommendation. Return the refusal if it breaks a rule."""
    return _submit(run_id, "recommendation", tried, {"recommendation": made})


def get_review_work(review_id: str) -> ReviewWork:
    """Return whose turn it is in the review of an award."""
    reply = _send("GET", f"{REVIEWS}/{review_id}").raise_for_status()
    return ReviewWork.model_validate_json(reply.text)


def may_ask_model(review_id: str) -> bool:
    """Return whether a specialist may ask its model. A review that may spend no more ends."""
    return _send("POST", f"{REVIEWS}/{review_id}/ask").raise_for_status().json()["may_ask"]


def submit_turn(review_id: str, turn: ReviewTurn, attempt: int, said: dict[str, Any]) -> str | None:
    """Submit a specialist's turn. Return the refusal if it breaks a rule."""
    chosen = {name: value for name, value in said["next_step"].items() if name != "kind"}
    concludes = said["next_step"]["kind"] == "conclude"
    work = {
        "finding": said["finding"],
        "citations": said["citations"],
        "handover": None if concludes else chosen,
        "conclusion": chosen if concludes else None,
    }
    body = turn.model_dump() | {"attempt": attempt, "work": work}
    return _refusal_in(_send("POST", f"{REVIEWS}/{review_id}/turns", body))


def stop_review(review_id: str, turn: ReviewTurn, reason: str) -> None:
    """Stop a review at a turn. It is ignored if the review has moved on."""
    body = turn.model_dump() | {"reason": reason}
    _send("POST", f"{REVIEWS}/{review_id}/stop", body).raise_for_status()


def record_review_call(review_id: str, role: str, call: dict[str, Any]) -> None:
    """Record what a specialist's model call used. The same call again is ignored."""
    body = {"role": role, **call}
    _send("POST", f"{REVIEWS}/{review_id}/model-calls", body).raise_for_status()


def _submit(run_id: str, operation: str, tried: Attempt, work: dict[str, Any]) -> str | None:
    """Submit a role's work, which the backend acts on once. Return the refusal, if any."""
    return _refusal_in(_send("POST", f"{RUNS}/{run_id}/{operation}", tried.model_dump() | work))


def _refusal_in(reply: Response) -> str | None:
    """Return the refusal that the backend answered with, if any."""
    if reply.status_code == codes.UNPROCESSABLE_CONTENT:
        return reply.json()["detail"]
    reply.raise_for_status()
    return None


def _send(method: str, path: str, body: dict[str, Any] | None = None) -> Response:
    """Send a request to the backend."""
    try:
        reply = connection.client().request(method, path, json=body)
    except TransportError as error:
        raise BackendUnavailable from error
    if reply.is_server_error:
        raise BackendUnavailable(reply)
    return reply
