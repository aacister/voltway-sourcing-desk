"""The answers that an evaluation asks for about each fixed award, and which of them are judged.

Each try has the analyst answer ANSWERS times. Its first answer is also reviewed, so that the three
ways of advising start from the same one and differ only in what was added to it.
"""

from collections import Counter, defaultdict

from sqlalchemy import Connection, exists, select, update

from backend.evaluation_events import Copy, write_copies
from backend.review_steps import start
from backend.statuses import EventStatus
from backend.tables import (
    evaluation_events,
    events,
    recommendations,
    reviews,
    test_awards,
)

ANSWERS = 3
JUDGED_TRIES = 3
NO_AWARD = "no award"

Answers = dict[int, str]  # By number. One that the analyst couldn't give is missing


def copy_awards(connection: Connection, evaluation_id: str, tries: int) -> None:
    """Write an event for every answer, to be started later."""
    query = select(test_awards.c.id, test_awards.c.test_event_id).order_by(test_awards.c.id)
    copies = [
        Copy(award.test_event_id, award.id, try_number, answer)
        for award in connection.execute(query).all()
        for try_number in range(1, tries + 1)
        for answer in range(1, ANSWERS + 1)
    ]
    write_copies(connection, evaluation_id, copies)


# A first answer that is given, and whose review has yet to start
AWAITS_REVIEW = (
    (evaluation_events.c.answer_number == 1)
    & (events.c.status == EventStatus.WAITING_FOR_AWARD)
    & ~exists().where(reviews.c.event_id == events.c.id)
)


def review_first_answers(connection: Connection, evaluation_id: str) -> None:
    """Start the review of each try's first answer, once it is given."""
    query = (
        select(events.c.id)
        .join(evaluation_events, evaluation_events.c.event_id == events.c.id)
        .where(
            evaluation_events.c.evaluation_id == evaluation_id,
            evaluation_events.c.ended_at.is_(None),
            AWAITS_REVIEW,
        )
    )
    for event_id in connection.execute(query).scalars().all():
        start(connection, event_id, None)


def most_common(answers: Answers) -> int:
    """Return the number of the first answer that gives the most common advice."""
    counts = Counter(answers.values())
    return max(answers, key=lambda number: (counts[answers[number]], -number))


def choose_what_to_judge(connection: Connection, evaluation_id: str) -> None:
    """Have the judge grade what each way advised on the first tries, and no answer twice."""
    query = (
        select(
            evaluation_events.c.event_id,
            evaluation_events.c.award_id,
            evaluation_events.c.try_number,
            evaluation_events.c.answer_number,
            recommendations.c.supplier_id,
        )
        .join(recommendations, recommendations.c.event_id == evaluation_events.c.event_id)
        .where(
            evaluation_events.c.evaluation_id == evaluation_id,
            evaluation_events.c.try_number <= JUDGED_TRIES,
        )
    )
    tries: dict[tuple[str, int], Answers] = defaultdict(dict)
    event_ids: dict[tuple[str, int, int], str] = {}
    for event_id, award_id, try_number, number, supplier_id in connection.execute(query):
        tries[award_id, try_number][number] = supplier_id or NO_AWARD
        event_ids[award_id, try_number, number] = event_id
    chosen = [
        event_ids[*which, number]
        for which, answers in tries.items()
        for number in {1, most_common(answers)} & answers.keys()
    ]
    judged = update(evaluation_events).where(evaluation_events.c.event_id.in_(chosen))
    connection.execute(judged.values(is_judged=True))
