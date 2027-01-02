"""The sourcing graph: which role works on an event at each of its steps.

The backend's records say where an event stands. After each step the graph waits for its next turn,
whether that comes from a person, from the suppliers or from the step before.
"""

from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from agents import api
from agents.analyst import recommend
from agents.event_step import EventStep, EventStepState, RoleWork
from agents.models import Role
from agents.planner import make_plan
from agents.role_step import build_role_step
from agents.scout import choose_suppliers

# By the event's status
ROLES = {
    "planning": RoleWork(Role.PLANNER, make_plan, api.submit_rfq),
    "shortlisting": RoleWork(Role.SCOUT, choose_suppliers, api.submit_shortlist),
    "analyzing": RoleWork(Role.ANALYST, recommend, api.submit_recommendation),
}


class EventState(TypedDict):
    """The turn that the agents are taking, and the step it is at."""

    run_id: str
    step: str
    turn: int


def build_sourcing(checkpoints: BaseCheckpointSaver[str]) -> CompiledStateGraph[EventState]:
    """Return the graph, saving its state after every node."""
    graph = StateGraph(EventState)
    graph.add_node(wait_for_turn)
    for step, how in ROLES.items():
        graph.add_node(step, build_role_step(EventStep(how), EventStepState))
        graph.add_edge(step, "wait_for_turn")
    graph.add_conditional_edges(START, _step, list(ROLES))
    graph.add_conditional_edges("wait_for_turn", _step, list(ROLES))
    return graph.compile(checkpointer=checkpoints)


def wait_for_turn(state: EventState) -> dict[str, Any]:
    """Wait until the event is the agents' to work on again. Say which turn is over."""
    return interrupt(state["turn"])


def _step(state: EventState) -> str:
    """Return the node for the step that the event is at."""
    return state["step"]
