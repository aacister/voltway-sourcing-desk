"""The graph in which a role does one piece of work: ask, record the cost, submit.

A process that dies inside a node runs that node again. So the model's answer is saved before its
cost is recorded or anything is done with it, and submitting it twice changes nothing.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from pydantic import BaseModel

from agents.asking import MODEL_FAILED
from agents.models import TRIES, Role
from openrouter import Answer, ModelFailed

Decide = Callable[[dict[str, Any], dict[str, Any] | None], Answer[Any]]


class StepState(TypedDict):
    """Where a step stands. What the role knows is read from the backend."""

    turn: int
    call: dict[str, Any] | None  # What the model's last answer used
    failures: int  # Answers that were unusable or refused, this turn
    attempt: int  # At submitting, this turn
    work: dict[str, Any] | None  # The role's last answer, unless it was unusable
    refusal: str | None


class RoleStep[S: StepState](ABC):
    """The nodes of the graph for one role, and what each kind of work does in its own way."""

    def __init__(self, role: Role, title: str, decide: Decide) -> None:
        """Work as the role does. People know it by its title."""
        self.role = role
        self.title = title
        self.decide = decide

    @abstractmethod
    def knows(self, state: S) -> dict[str, Any] | None:
        """Return what the role may know, or None if it may not ask its model."""

    @abstractmethod
    def record(self, state: S, call: dict[str, Any]) -> None:
        """Record what a model call used."""

    @abstractmethod
    def hand_in(self, state: S, work: dict[str, Any]) -> str | None:
        """Submit the work. Return the refusal if it breaks a rule."""

    @abstractmethod
    def give_up(self, state: S, reason: str) -> None:
        """Stop the turn, for a person to have it try again."""

    def begin(self, state: S) -> dict[str, Any]:
        """Forget any earlier turn."""
        return {"call": None, "failures": 0, "attempt": 0, "work": None, "refusal": None}

    def ask(self, state: S) -> dict[str, Any]:
        """Have the role decide, without submitting it."""
        known = self.knows(state)
        if known is None:
            return _gives_up()
        refused = {"work": state["work"], "reason": state["refusal"]} if state["refusal"] else None
        try:
            decided, call = self.decide(known, refused)
        except ModelFailed:
            return _gives_up()
        used = call and call.model_dump(mode="json")
        if decided is None:
            unusable = {"work": None, "refusal": None}
            return {"call": used, "failures": state["failures"] + 1, **unusable}
        work: BaseModel = decided
        return {
            "call": used,
            "attempt": state["attempt"] + 1,
            "work": work.model_dump(mode="json"),
            "refusal": None,
        }

    def record_call(self, state: S) -> None:
        """Record what the model's answer cost, whether or not it was usable."""
        if state["call"]:
            self.record(state, state["call"])

    def submit(self, state: S) -> dict[str, Any]:
        """Hand the work to the backend, which checks it against the rules."""
        assert state["work"]
        refusal = self.hand_in(state, state["work"])
        return {"refusal": refusal, "failures": state["failures"] + (refusal is not None)}

    def stop(self, state: S) -> None:
        """Hand over to a person."""
        broken = f"The {self.title}'s work broke a rule too often. {state['refusal']}"
        self.give_up(state, broken if state["refusal"] else MODEL_FAILED)


def build_role_step[S: StepState](
    step: RoleStep[S], state: type[S], leave: Callable[..., Command[Any]] | None = None
) -> CompiledStateGraph[S]:
    """Return the graph for one role. The graph it is part of saves its state.

    Once its work is accepted, `leave` may say where in that graph to go next.
    """
    graph = StateGraph(state)
    for node in (step.begin, step.ask, step.record_call, step.submit, step.stop):
        graph.add_node(node)
    if leave:
        graph.add_node("leave", leave)
    graph.add_edge(START, "begin")
    graph.add_edge("begin", "ask")
    graph.add_edge("ask", "record_call")
    graph.add_conditional_edges("record_call", _after_answer, ["submit", "ask", "stop"])
    accepted = "leave" if leave else END
    graph.add_conditional_edges(
        "submit", _after_submitting, {"ask": "ask", "stop": "stop", "accepted": accepted}
    )
    graph.add_edge("stop", END)
    return graph.compile()


def _gives_up() -> dict[str, Any]:
    """Return the state that leads to stopping without another try."""
    return {"call": None, "failures": TRIES, "work": None, "refusal": None}


def _after_answer(state: StepState) -> str:
    """Return the node that follows the model's answer."""
    return "submit" if state["work"] else _after_failure(state)


def _after_submitting(state: StepState) -> str:
    """Return the node that follows the backend's verdict."""
    return _after_failure(state) if state["refusal"] else "accepted"


def _after_failure(state: StepState) -> str:
    """Return whether to ask again or give up."""
    return "ask" if state["failures"] < TRIES else "stop"
