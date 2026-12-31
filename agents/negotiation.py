"""The graph that negotiates with one supplier. Code chooses every step, the model every offer.

A process that dies inside a node runs that node again. So the model's answer is saved before
anything is done with it, and doing any step twice changes nothing.
"""

from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from agents import api
from agents.models import TRIES
from agents.negotiator import Counteroffer, ModelFailed, Move, RefusedMove, decide

MODEL_FAILED = f"The model couldn't be reached or gave no usable answer, {TRIES} times."


class State(TypedDict):
    """Where a negotiation stands. The conversation itself is read from the backend."""

    negotiation_id: str
    round: int  # The one the supplier has answered
    call: dict[str, Any] | None  # What the model's last answer used
    failures: int  # Of the model, in a row
    attempt: int  # At a move in this round
    move: dict[str, Any]
    refusal: str | None
    is_stopped: bool


def first_state(negotiation_id: str, answered_round: int) -> State:
    """Return the state to start from after a round's answer."""
    return State(
        negotiation_id=negotiation_id,
        round=answered_round,
        call=None,
        failures=0,
        attempt=0,
        move={},
        refusal=None,
        is_stopped=False,
    )


def build_negotiation(checkpoints: BaseCheckpointSaver[str]) -> CompiledStateGraph[State]:
    """Return the graph, saving its state after every step."""
    graph = StateGraph(State)
    for node in (respond, record_call, make_move, stop, wait_for_reply, wait_for_manager):
        graph.add_node(node)
    graph.add_edge(START, "respond")
    graph.add_edge("respond", "record_call")
    graph.add_conditional_edges("record_call", after_answer, ["make_move", "respond", "stop"])
    graph.add_conditional_edges(
        "make_move", after_move, ["respond", "wait_for_reply", "wait_for_manager", END]
    )
    graph.add_edge("stop", "wait_for_manager")
    graph.add_edge("wait_for_reply", "respond")
    graph.add_edge("wait_for_manager", "respond")
    return graph.compile(checkpointer=checkpoints)


def respond(state: State) -> dict[str, Any]:
    """Decide the next move, without making it."""
    negotiation = api.get_negotiation(state["negotiation_id"])
    refused = RefusedMove(state["move"], state["refusal"]) if state["refusal"] else None
    try:
        move, call = decide(negotiation.known, refused)
    except ModelFailed:
        return {"call": None, "failures": TRIES}
    used = call and call.model_dump(mode="json")
    if move is None:
        return {"call": used, "failures": state["failures"] + 1}
    decided = {"attempt": state["attempt"] + 1, "move": move.model_dump()}
    return {"call": used, "failures": 0, **decided}


def record_call(state: State) -> None:
    """Record what the model's answer cost, whether or not it was a move."""
    if state["call"]:
        api.record_model_call(state["negotiation_id"], state["call"])


def after_answer(state: State) -> str:
    """Return the step that follows the model's answer."""
    if state["failures"] == 0:
        return "make_move"
    return "respond" if state["failures"] < TRIES else "stop"


def make_move(state: State) -> dict[str, Any]:
    """Make the move that was decided."""
    refusal = api.make_move(
        state["negotiation_id"], state["round"], state["attempt"], state["move"]
    )
    if refusal is None:
        return {"refusal": None, "is_stopped": False}
    return {"refusal": refusal.detail, "is_stopped": refusal.is_stopped}


def after_move(state: State) -> str:
    """Return the step that follows a move."""
    if state["is_stopped"]:
        return "wait_for_manager"
    if state["refusal"]:
        return "respond"
    decision = Move.model_validate(state["move"]).decision
    return "wait_for_reply" if isinstance(decision, Counteroffer) else END


def stop(state: State) -> None:
    """Hand over to the category manager when the model fails."""
    api.record_stop(state["negotiation_id"], state["round"], MODEL_FAILED)


def wait_for_reply(state: State) -> dict[str, Any]:
    """Wait for the supplier to answer the next round."""
    return {"round": interrupt(state["round"] + 1), "attempt": 0}


def wait_for_manager(state: State) -> dict[str, Any]:
    """Wait for the category manager to let this round carry on."""
    return {"round": interrupt(state["round"]), "failures": 0}
