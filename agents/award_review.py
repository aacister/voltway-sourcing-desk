"""The award review: a swarm of specialists, each of which chooses who goes next.

It is the one place where agents, and not code, choose which agent works next. The backend holds
what was said and the rules, such as that nobody concludes before everyone has had a turn.
"""

from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from agents import api
from agents.models import Role
from agents.role_step import RoleStep, StepState, build_role_step
from agents.specialists import SPECIALISTS


class MovedOn(Exception):
    """The review isn't at this specialist's turn any more."""


class ReviewState(TypedDict):
    """The turn that a review is at, and whose it is."""

    review_id: str
    run: int
    turn: int
    specialist: str


class TurnState(StepState):
    """Where a specialist's turn stands."""

    review_id: str
    run: int


class SpecialistStep(RoleStep[TurnState]):
    """A specialist's turn in a review."""

    def knows(self, state: TurnState) -> dict[str, Any] | None:
        """Return what the specialist may know, or None once the review may spend no more.

        Another copy of the agents, as when a new version starts, may have moved the review on.
        """
        work = api.get_review_work(state["review_id"])
        at = (work.is_agents_turn, work.specialist, work.turn, work.run)
        if at != (True, self.role, state["turn"], state["run"]):
            raise MovedOn
        return work.known if api.may_ask_model(state["review_id"]) else None

    def record(self, state: TurnState, call: dict[str, Any]) -> None:
        """Record what a model call used."""
        api.record_review_call(state["review_id"], self.role, call)

    def hand_in(self, state: TurnState, work: dict[str, Any]) -> str | None:
        """Submit the turn. Return the refusal if it breaks a rule."""
        return api.submit_turn(state["review_id"], _turn(state), state["attempt"], work)

    def give_up(self, state: TurnState, reason: str) -> None:
        """Stop the review until somebody has it try again."""
        api.stop_review(state["review_id"], _turn(state), reason)


def build_award_review(checkpoints: BaseCheckpointSaver[str]) -> CompiledStateGraph[ReviewState]:
    """Return the swarm, saving its state after every node."""
    graph = StateGraph(ReviewState)
    for role, decide in SPECIALISTS.items():
        step = SpecialistStep(role, f"{role.replace('_', ' ')} specialist", decide)
        turn = build_role_step(step, TurnState, leave=hand_over)
        others = [other for other in SPECIALISTS if other != role]
        graph.add_node(role, turn, destinations=(*others, END))
    graph.add_conditional_edges(START, _whose_turn, list(SPECIALISTS))
    return graph.compile(checkpointer=checkpoints)


def hand_over(state: TurnState) -> Command[Any]:
    """Go to the specialist that this one chose, or end if it concluded."""
    assert state["work"]
    chosen = state["work"]["next_step"]
    if chosen["kind"] == "conclude":
        return Command(graph=Command.PARENT, goto=END)
    after = {"turn": state["turn"] + 1, "specialist": chosen["to"]}
    return Command(graph=Command.PARENT, goto=chosen["to"], update=after)


def _whose_turn(state: ReviewState) -> str:
    """Return the node of the specialist whose turn it is."""
    return Role(state["specialist"])


def _turn(state: TurnState) -> api.ReviewTurn:
    """Return which turn of the review this is."""
    return api.ReviewTurn(turn=state["turn"], run=state["run"])
