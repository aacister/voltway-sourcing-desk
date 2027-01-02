"""Why a specialist's turn in a review goes back to it."""

import re

from sqlalchemy import Connection

from backend.figures import figures_not_in, sections_in
from backend.policy_records import cited
from backend.review_input import SpecialistInput
from backend.review_records import Conclusion, Handover, TurnWork
from backend.statuses import Specialist

# The view is read on its own, and graded without saying who wrote it
WRITERS = re.compile(r"\b(analysts?|specialists?|(the|this|our) review)\b", re.IGNORECASE)


def turn_refusals(
    connection: Connection, known: SpecialistInput, specialist: Specialist, work: TurnWork
) -> list[str]:
    """Return every reason a turn can't be used."""
    text = "\n".join(_texts(work))
    sections = sections_in(text) | set(work.citations)
    unknown = sorted(sections - {section.id for section in cited(connection, list(sections))})
    invented = figures_not_in(text, known.model_dump_json())
    return [
        *([] if work.finding else ["Say what you found."]),
        *_next_step_problems(known, specialist, work),
        *([f"There is no {', '.join(unknown)} in our policy."] if unknown else []),
        *([f"You weren't given these figures: {'; '.join(invented)}."] if invented else []),
    ]


def _texts(work: TurnWork) -> list[str]:
    """Return everything a specialist wrote on its turn."""
    texts = [work.finding]
    if work.handover:
        texts.append(work.handover.question)
    if work.conclusion:
        said = work.conclusion
        texts += [said.view, said.would_change_it, said.disagreements]
    return texts


def _next_step_problems(
    known: SpecialistInput, specialist: Specialist, work: TurnWork
) -> list[str]:
    """Return what is wrong with how a turn ends."""
    if work.handover and not work.conclusion:
        return _handover_problems(known, specialist, work.handover)
    if work.conclusion and not work.handover:
        return _conclusion_problems(known, work.conclusion)
    return ["Either hand over or conclude, and not both."]


def _handover_problems(
    known: SpecialistInput, specialist: Specialist, handover: Handover
) -> list[str]:
    """Return what is wrong with a handover."""
    return [
        *(["This is the last turn, so you must conclude."] if known.turns_left == 1 else []),
        *(["Hand over to another specialist."] if handover.to == specialist else []),
        *([] if handover.question else ["Ask the next specialist a question."]),
    ]


def _conclusion_problems(known: SpecialistInput, conclusion: Conclusion) -> list[str]:
    """Return what is wrong with a conclusion."""
    with_offer = {offer.supplier_id for offer in known.offers}
    missing = ", ".join(known.yet_to_speak)
    is_told = WRITERS.search(f"{conclusion.view} {conclusion.would_change_it}")
    is_offer = conclusion.supplier_id is None or conclusion.supplier_id in with_offer
    return [
        *([f"You can't conclude before these have had a turn: {missing}."] if missing else []),
        *([] if is_offer else ["Prefer a supplier that made a final offer, or no award."]),
        *([] if conclusion.view else ["Say what the shared view is."]),
        *([] if conclusion.would_change_it else ["Say what would change the view."]),
        *(["Write the view without mentioning who advised it."] if is_told else []),
    ]
