"""The analyst's recommendation: checked against what it was given, and recorded."""

from typing import Annotated

from pydantic import BaseModel, StringConstraints
from sqlalchemy import Connection, insert

from backend.event_input import AnalystInput
from backend.event_steps import move_on
from backend.figures import figures_not_in, sections_in
from backend.refusal import Refusal
from backend.statuses import EventStatus
from backend.tables import recommendations

RECOMMENDATION = "POL-6.2"


class Recommended(BaseModel):
    """The analyst's work. No supplier means no award."""

    supplier_id: str | None
    explanation: Annotated[str, StringConstraints(strip_whitespace=True)]
    citations: list[str]


def recommendation_refusals(known: AnalystInput, made: Recommended) -> list[Refusal]:
    """Return every reason the recommendation can't be used."""
    with_offer = {offer.cost.supplier_id for offer in known.offers}
    sections = sections_in(made.explanation) | set(made.citations)
    unknown = sorted(sections - {section.id for section in known.policy})
    invented = figures_not_in(made.explanation, known.model_dump_json())
    problems = [
        *_choice_problems(made.supplier_id, with_offer),
        *([] if made.explanation else ["The explanation is empty"]),
        *([] if made.citations else ["Cite the policy sections you relied on"]),
        *([f"You weren't given {', '.join(unknown)}"] if unknown else []),
        *([f"These figures aren't ones you were given: {'; '.join(invented)}"] if invented else []),
    ]
    return [Refusal(RECOMMENDATION, problem) for problem in problems]


def record_recommendation(connection: Connection, event_id: str, made: Recommended) -> None:
    """Record the recommendation, and wait for a person to make the award."""
    move_on(connection, event_id, EventStatus.ANALYZING, EventStatus.WAITING_FOR_AWARD)
    connection.execute(insert(recommendations).values(event_id=event_id, **made.model_dump()))


def _choice_problems(supplier_id: str | None, with_offer: set[str]) -> list[str]:
    """Return what is wrong with the supplier recommended."""
    if not with_offer:
        return ["There is no final offer to recommend"] if supplier_id else []
    if supplier_id not in with_offer:
        return ["Recommend a supplier that made a final offer"]
    return []
