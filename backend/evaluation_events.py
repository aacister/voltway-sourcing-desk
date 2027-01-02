"""An evaluation's own copies of its set's events, run as real ones are."""

from sqlalchemy import Connection, func, insert, select, update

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


def copy_events(connection: Connection, evaluation_id: str, test_set: TestSet) -> None:
    """Write an evaluation's own events, their RFQs approved, to be started later."""
    in_set = select(test_events).where(test_events.c.set == test_set)
    for original in connection.execute(in_set.order_by(test_events.c.id)).mappings():
        planned = waiting_for_approval(original["opens_on"])
        event = dict(original) | planned | {"id": new_event_id()}
        rfq = event | {
            "event_id": event["id"],
            "citations": [],
            "approved_by": event["requested_by"],
            "approved_at": planned["clock_time"],
        }
        copy = {
            "event_id": event["id"],
            "evaluation_id": evaluation_id,
            "test_event_id": original["id"],
        }
        for table, record in ((events, event), (rfqs, rfq), (evaluation_events, copy)):
            values = {c.name: record[c.name] for c in table.columns if c.name in record}
            connection.execute(insert(table).values(values))


def start_next(connection: Connection, evaluation_id: str) -> list[int]:
    """Start the next event if there is room for it, and return the messages to deliver."""
    of_evaluation = evaluation_events.c.evaluation_id == evaluation_id
    started = evaluation_events.c.started_at.is_not(None)
    running = select(func.count()).where(
        of_evaluation, started, evaluation_events.c.ended_at.is_(None)
    )
    if connection.execute(running).scalar_one() >= AT_ONCE:
        return []
    waiting = select(evaluation_events.c.event_id).where(of_evaluation, ~started)
    first = waiting.order_by(evaluation_events.c.test_event_id).limit(1)
    event_id = connection.execute(first).scalar_one_or_none()
    if event_id is None:
        return []
    start = update(evaluation_events).where(evaluation_events.c.event_id == event_id)
    connection.execute(start.values(started_at=now()))
    return _invite_all(connection, event_id)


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
