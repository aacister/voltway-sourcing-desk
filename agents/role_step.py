"""The graph in which a role does its step of an event: ask, record the cost, submit.

A process that dies inside a node runs that node again. So the model's answer is saved before its
cost is recorded or anything is done with it, and submitting it twice changes nothing.
"""

from collections.abc import Callable
from typing import Any, NamedTuple, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel

from agents import api
from agents.asking import MODEL_FAILED
from agents.models import TRIES, Role
from openrouter import Answer, ModelFailed

Decide = Callable[[dict[str, Any], dict[str, Any] | None], Answer[Any]]


class RoleWork(NamedTuple):
    """How a role works: how it decides, and the backend's operation that takes its decision."""

    role: Role
    decide: Decide
    submit: Callable[[str, api.Attempt, dict[str, Any]], str | None]


class StepState(TypedDict):
    """Where a step stands. What the role knows is read from the backend."""

    run_id: str
    turn: int
    call: dict[str, Any] | None  # What the model's last answer used
    failures: int  # Answers that were unusable or refused, this turn
    attempt: int  # At submitting, this turn
    work: dict[str, Any] | None  # The role's last answer, unless it was unusable
    refusal: str | None


class RoleStep:
    """The nodes of the graph for one role."""

    def __init__(self, how: RoleWork) -> None:
        """Work as the role does."""
        self.how = how

    def begin(self, state: StepState) -> dict[str, Any]:
        """Forget any earlier turn."""
        return {"call": None, "failures": 0, "attempt": 0, "work": None, "refusal": None}

    def ask(self, state: StepState) -> dict[str, Any]:
        """Have the role decide, without submitting it."""
        known = api.get_event_work(state["run_id"]).known
        refused = {"work": state["work"], "reason": state["refusal"]} if state["refusal"] else None
        try:
            decided, call = self.how.decide(known, refused)
        except ModelFailed:
            return {"call": None, "failures": TRIES, "work": None, "refusal": None}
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

    def record_call(self, state: StepState) -> None:
        """Record what the model's answer cost, whether or not it was usable."""
        if state["call"]:
            api.record_event_call(state["run_id"], self.how.role, state["call"])

    def submit(self, state: StepState) -> dict[str, Any]:
        """Hand the work to the backend, which checks it against the rules."""
        assert state["work"]
        tried = api.Attempt(turn=state["turn"], attempt=state["attempt"])
        refusal = self.how.submit(state["run_id"], tried, state["work"])
        return {"refusal": refusal, "failures": state["failures"] + (refusal is not None)}

    def stop(self, state: StepState) -> None:
        """Hand over to the category manager."""
        broken = f"The {self.how.role}'s work broke a rule too often. {state['refusal']}"
        reason = broken if state["refusal"] else MODEL_FAILED
        api.stop_event_work(state["run_id"], state["turn"], reason)


def build_role_step(how: RoleWork) -> CompiledStateGraph[StepState]:
    """Return the graph for one role. The graph it is part of saves its state."""
    step = RoleStep(how)
    graph = StateGraph(StepState)
    for node in (step.begin, step.ask, step.record_call, step.submit, step.stop):
        graph.add_node(node)
    graph.add_edge(START, "begin")
    graph.add_edge("begin", "ask")
    graph.add_edge("ask", "record_call")
    graph.add_conditional_edges("record_call", _after_answer, ["submit", "ask", "stop"])
    graph.add_conditional_edges("submit", _after_submitting, ["ask", "stop", END])
    graph.add_edge("stop", END)
    return graph.compile()


def _after_answer(state: StepState) -> str:
    """Return the node that follows the model's answer."""
    return "submit" if state["work"] else _after_failure(state)


def _after_submitting(state: StepState) -> str:
    """Return the node that follows the backend's verdict."""
    return _after_failure(state) if state["refusal"] else END


def _after_failure(state: StepState) -> str:
    """Return whether to ask again or give up."""
    return "ask" if state["failures"] < TRIES else "stop"
