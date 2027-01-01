"""Everything the agents that work on a whole event may know. The one place that decides it."""

from datetime import date

from pydantic import BaseModel
from sqlalchemy import Connection

from backend.event_records import Event
from backend.fairness import MIN_DAYS_TO_QUOTE
from backend.policy_records import Section, sections_under

DELIVERY_PLACE = "Columbus, Ohio, US"  # Where goods go unless a request says otherwise
PLANNING_POLICY = ("POL-2.", "POL-3.", "POL-5.")
SPEC_LIBRARY = "SPEC-"


class Answered(BaseModel):
    """A question the planner asked before, with the category manager's answer."""

    question: str
    answer: str


class PlannerInput(BaseModel):
    """What the planner knows. It never holds a price."""

    today: date
    category: str
    request: str
    answers: list[Answered]
    usual_delivery_place: str = DELIVERY_PLACE
    min_days_to_quote: int = MIN_DAYS_TO_QUOTE
    spec_library: list[Section]
    policy: list[Section]


def planner_input(connection: Connection, event: Event) -> PlannerInput:
    """Return what the planner may know."""
    return PlannerInput(
        today=event.clock.time.date(),
        category=event.category,
        request=event.request,
        answers=[
            Answered(question=q.question, answer=q.answer)
            for q in event.questions
            if q.answer is not None
        ],
        spec_library=sections_under(connection, SPEC_LIBRARY),
        policy=sections_under(connection, *PLANNING_POLICY),
    )
