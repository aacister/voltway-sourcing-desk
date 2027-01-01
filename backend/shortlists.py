"""The scout's shortlist: checked, recorded, and sent the RFQ, all at once."""

from typing import Annotated

from pydantic import BaseModel, StringConstraints
from sqlalchemy import Connection, insert

from backend.candidates import Asked, Candidate, candidates_for
from backend.eligibility import HOW_MANY, WHO_QUALIFIES, number_refusals, shortage_refusals
from backend.event_clock import start_clock
from backend.event_records import PlannedEvent
from backend.event_steps import move_on
from backend.refusal import Refusal
from backend.rfq_message import rfq_for_suppliers
from backend.statuses import EventStatus
from backend.tables import shortlist_entries
from backend.threads import Invitation, open_threads


class Choice(BaseModel):
    """Whether the scout invites a supplier, and why."""

    supplier_id: str
    is_chosen: bool
    reason: Annotated[str, StringConstraints(strip_whitespace=True)]


class Shortlist(BaseModel):
    """The scout's work: a choice about every supplier that qualifies."""

    choices: list[Choice]


def qualifying_for(connection: Connection, event: PlannedEvent) -> list[Candidate]:
    """Return the suppliers that qualify for an event's RFQ as it was approved."""
    asked = Asked.model_validate(event.rfq.model_dump())
    return [c for c in candidates_for(connection, event, asked) if not c.refusals]


def shortlist_refusals(
    connection: Connection, event: PlannedEvent, shortlist: Shortlist
) -> list[Refusal]:
    """Return every reason the shortlist can't be used."""
    names = {c.supplier.id: c.supplier.name for c in qualifying_for(connection, event)}
    about = {choice.supplier_id for choice in shortlist.choices}
    chosen = [choice.supplier_id for choice in shortlist.choices if choice.is_chosen]
    unfit = [f"{id_} doesn't qualify for this RFQ" for id_ in sorted(about - names.keys())]
    unsaid = [f"{names[id_]} is missing" for id_ in sorted(names.keys() - about)]
    blank = [f"{c.supplier_id} has no reason" for c in shortlist.choices if not c.reason]
    repeated = len(shortlist.choices) > len(about)
    return [
        *(Refusal(WHO_QUALIFIES, problem) for problem in [*unfit, *unsaid, *blank]),
        *([Refusal(HOW_MANY, "A supplier is listed more than once")] if repeated else []),
        *shortage_refusals(len(names), event.rfq.few_suppliers_reason),
        *number_refusals(len(chosen), len(names)),
    ]


def invite(connection: Connection, event: PlannedEvent, shortlist: Shortlist) -> list[int]:
    """Record the shortlist and write the RFQ to everyone on it. Return the messages to deliver."""
    move_on(connection, event.id, EventStatus.SHORTLISTING, EventStatus.NEGOTIATING)
    connection.execute(
        insert(shortlist_entries),
        [{"event_id": event.id, **choice.model_dump()} for choice in shortlist.choices],
    )
    risky = {c.supplier.id for c in qualifying_for(connection, event) if c.needs_risk_reason}
    invitations = [
        Invitation(
            supplier_id=c.supplier_id, risk_reason=c.reason if c.supplier_id in risky else None
        )
        for c in shortlist.choices
        if c.is_chosen
    ]
    # Standing still until now, so that suppliers get every day they were promised (POL-3.4)
    time = start_clock(connection, event.id)
    return open_threads(connection, event.id, rfq_for_suppliers(event.rfq), invitations, time)
