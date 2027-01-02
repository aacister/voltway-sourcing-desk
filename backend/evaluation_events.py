"""An evaluation's own copies of its set's events, run as real ones are."""

from typing import Any, NamedTuple

from sqlalchemy import Connection, Table, func, insert, select, update

from backend.award_offers import AWARDS_AT_ONCE, place_offers
from backend.clock import now
from backend.event_ids import new_event_id
from backend.event_records import PlannedEvent, find_event
from backend.event_steps import give_agents_turn
from backend.planned_events import waiting_for_approval
from backend.shortlists import Choice, Shortlist, invite, qualifying_for
from backend.statuses import EventStatus, TestSet
from backend.tables import evaluation_events, events, rfqs, test_events

AT_ONCE = 3  # More would queue for the database's few connections
WHY_INVITED = "It qualifies."


class Copy(NamedTuple):
    """A test event to copy, whole or as one answer about a fixed award."""

    test_event_id: str
    award_id: str | None = None
    try_number: int | None = None
    answer_number: int | None = None


def copy_events(connection: Connection, evaluation_id: str, test_set: TestSet) -> None:
    """Write an evaluation's own events, their RFQs approved, to be started later."""
    in_set = select(test_events.c.id).where(test_events.c.set == test_set)
    found = connection.execute(in_set.order_by(test_events.c.id)).scalars()
    write_copies(connection, evaluation_id, [Copy(test_event_id) for test_event_id in found])


def write_copies(connection: Connection, evaluation_id: str, copies: list[Copy]) -> None:
    """Write events that are an evaluation's own, all at once, as there can be many."""
    originals = {row["id"]: row for row in connection.execute(select(test_events)).mappings()}
    records: dict[Table, list[dict[str, Any]]] = {events: [], rfqs: [], evaluation_events: []}
    for copy in copies:
        original = originals[copy.test_event_id]
        planned = waiting_for_approval(original["opens_on"])
        event = dict(original) | planned | {"id": new_event_id()}
        rfq = event | {
            "event_id": event["id"],
            "citations": [],
            "approved_by": event["requested_by"],
            "approved_at": planned["clock_time"],
        }
        own = copy._asdict() | {
            "event_id": event["id"],
            "evaluation_id": evaluation_id,
            "is_judged": copy.award_id is None,  # Of an award's answers, only some are
        }
        for table, record in ((events, event), (rfqs, rfq), (evaluation_events, own)):
            values = {c.name: record[c.name] for c in table.columns if c.name in record}
            records[table].append(values)
    for table, rows in records.items():
        connection.execute(insert(table), rows)


def start_next(connection: Connection, evaluation_id: str) -> list[int]:
    """Start the next event if there is room for it, and return the messages to deliver."""
    of_evaluation = evaluation_events.c.evaluation_id == evaluation_id
    started = evaluation_events.c.started_at.is_not(None)
    waiting = select(evaluation_events.c.event_id, evaluation_events.c.award_id).where(
        of_evaluation, ~started
    )
    # Every award's first try comes before any second, so that stopping leaves whole tries
    in_order = waiting.order_by(
        evaluation_events.c.try_number,
        evaluation_events.c.test_event_id,
        evaluation_events.c.award_id,
        evaluation_events.c.answer_number,
    )
    first = connection.execute(in_order.limit(1)).one_or_none()
    if first is None:
        return []
    running = select(func.count()).where(
        of_evaluation, started, evaluation_events.c.ended_at.is_(None)
    )
    if connection.execute(running).scalar_one() >= (AWARDS_AT_ONCE if first.award_id else AT_ONCE):
        return []
    start = update(evaluation_events).where(evaluation_events.c.event_id == first.event_id)
    connection.execute(start.values(started_at=now()))
    if first.award_id:
        place_offers(connection, first.event_id, first.award_id)
        return []
    return _invite_all(connection, first.event_id)


def _invite_all(connection: Connection, event_id: str) -> list[int]:
    """Send an event's RFQ to every supplier that qualifies, in place of the scout's choice."""
    give_agents_turn(
        connection, event_id, EventStatus.WAITING_FOR_RFQ_APPROVAL, EventStatus.SHORTLISTING
    )
    event = find_event(connection, event_id, PlannedEvent)
    assert event  # Every copy has an RFQ
    choices = [
        Choice(supplier_id=candidate.supplier.id, is_chosen=True, reason=WHY_INVITED)
        for candidate in qualifying_for(connection, event)
    ]
    return invite(connection, event, Shortlist(choices=choices))
