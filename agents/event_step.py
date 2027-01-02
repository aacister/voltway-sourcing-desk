"""How the planner, the scout and the analyst each do their step of an event."""

from collections.abc import Callable
from typing import Any, NamedTuple

from agents import api
from agents.models import Role
from agents.role_step import Decide, RoleStep, StepState


class RoleWork(NamedTuple):
    """How a role works: how it decides, and the backend's operation that takes its decision."""

    role: Role
    decide: Decide
    submit: Callable[[str, api.Attempt, dict[str, Any]], str | None]


class EventStepState(StepState):
    """Where a step of an event stands."""

    run_id: str


class EventStep(RoleStep[EventStepState]):
    """A role's work on a whole event."""

    def __init__(self, how: RoleWork) -> None:
        """Work as the role does."""
        super().__init__(how.role, how.role, how.decide)
        self.how = how

    def knows(self, state: EventStepState) -> dict[str, Any]:
        """Return what the role may know."""
        return api.get_event_work(state["run_id"]).known

    def record(self, state: EventStepState, call: dict[str, Any]) -> None:
        """Record what a model call used."""
        api.record_event_call(state["run_id"], self.role, call)

    def hand_in(self, state: EventStepState, work: dict[str, Any]) -> str | None:
        """Submit the work. Return the refusal if it breaks a rule."""
        tried = api.Attempt(turn=state["turn"], attempt=state["attempt"])
        return self.how.submit(state["run_id"], tried, work)

    def give_up(self, state: EventStepState, reason: str) -> None:
        """Stop the turn until the category manager tries again."""
        api.stop_event_work(state["run_id"], state["turn"], reason)
