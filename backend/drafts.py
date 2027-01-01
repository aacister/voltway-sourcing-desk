"""What the planner makes of a request: a draft RFQ, or a question for the category manager."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field
from sqlalchemy import Connection, insert, update

from backend.event_records import Event
from backend.event_steps import move_on
from backend.policy_records import cited
from backend.products import find_product
from backend.refusal import Refusal
from backend.rfq_rules import CONTENTS, CURRENCY, Terms, rfq_refusals
from backend.statuses import EventStatus
from backend.suggested_prices import suggest_prices
from backend.tables import events, questions, rfqs


class Draft(Terms):
    """An RFQ for the category manager to approve, with the sections it is based on."""

    kind: Literal["draft"]
    title: str
    product: str
    citations: list[str]


class Query(BaseModel):
    """What only the category manager can say."""

    kind: Literal["question"]
    question: str


Plan = Annotated[Draft | Query, Field(discriminator="kind")]


def take_plan(connection: Connection, event: Event, plan: Draft | Query) -> list[Refusal]:
    """Record the planner's work and move the event on, or return why it can't be used."""
    if isinstance(plan, Query):
        return _ask(connection, event, plan.question)
    return _draft(connection, event, plan)


def _ask(connection: Connection, event: Event, question: str) -> list[Refusal]:
    """Put a question to the category manager."""
    if not question.strip():
        return [Refusal(CONTENTS, "The question is blank")]
    connection.execute(insert(questions).values(event_id=event.id, question=question))
    move_on(connection, event.id, EventStatus.PLANNING, EventStatus.NEEDS_DETAILS)
    return []


def _draft(connection: Connection, event: Event, draft: Draft) -> list[Refusal]:
    """Put an RFQ up for approval, with prices that the planner never sees."""
    product = find_product(connection, draft.product)
    if product is None or product.category != event.category:
        reason = f"{draft.product} is not a {event.category} product in the spec library"
        return [Refusal(CONTENTS, reason)]
    today = event.clock.time.date()
    broken = [*rfq_refusals(draft, product, today), *_label_refusals(connection, draft)]
    if broken:
        return broken
    terms = draft.model_dump(include=set(Terms.model_fields) | {"product", "citations"})
    connection.execute(insert(rfqs).values(event_id=event.id, currency=CURRENCY, **terms))
    prices = suggest_prices(connection, product.code, draft.quantity, today)
    planned = {"title": draft.title} | (prices.model_dump() if prices else {})
    connection.execute(update(events).where(events.c.id == event.id).values(planned))
    move_on(connection, event.id, EventStatus.PLANNING, EventStatus.WAITING_FOR_RFQ_APPROVAL)
    return []


def _label_refusals(connection: Connection, draft: Draft) -> list[Refusal]:
    """Return what is wrong with a draft's title or the sections it cites."""
    if not draft.title.strip():
        return [Refusal(CONTENTS, "The RFQ needs a title")]
    if not draft.citations:
        return [Refusal(CONTENTS, "The RFQ must cite the sections it is based on")]
    known = {citation.id for citation in cited(connection, draft.citations)}
    made_up = [id_ for id_ in draft.citations if id_ not in known]
    return [Refusal(CONTENTS, f"There is no section {', '.join(made_up)}")] if made_up else []
