"""An event's final offers by total cost, and the analyst's view of them, as people read them."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.policy_records import Citation, cited
from backend.statuses import ThreadStatus
from backend.tables import cost_breakdowns, events, recommendations, suppliers, threads, users
from backend.thread_records import Offer, Thread

NEAR_TIE = Decimal("0.01")  # Of the lower total (POL-6.2)
HUNDREDTH = Decimal("0.01")


class ComparedOffer(BaseModel):
    """A final offer, its total cost in US dollars, and each rate it was worked out from."""

    rank: int
    thread_id: int
    supplier_id: str
    supplier_name: str
    country: str
    offer: Offer
    price: Decimal
    freight: Decimal
    duty: Decimal
    quality_risk: Decimal
    payment_credit: Decimal
    total: Decimal
    per_unit: Decimal
    chargeable_weight_kg: Decimal
    freight_usd_per_kg: Decimal
    freight_effective_from: date
    duty_rate_pct: Decimal
    duty_effective_from: date
    defect_rate_pct: Decimal
    more_than_first: Decimal
    more_than_first_pct: Decimal
    needs_director: bool  # To award it, as its price is over the category manager's limit (POL-1.3)


class Recommendation(BaseModel):
    """What the analyst recommends. No supplier means no award."""

    supplier_id: str | None
    supplier_name: str | None
    explanation: str
    citations: list[Citation]


def compared_offers(
    connection: Connection, event_id: str, on_event: list[Thread]
) -> list[ComparedOffer]:
    """Return an event's final offers once they are compared, the lowest total cost first."""
    query = (
        select(cost_breakdowns, threads.c.supplier_id, suppliers.c.country, suppliers.c.name)
        .join_from(cost_breakdowns, threads)
        .join(suppliers)
        .where(threads.c.event_id == event_id)
    )
    rows = list(connection.execute(query).mappings())
    if not rows:
        return []
    rows.sort(key=lambda row: (row["total"], row["name"]))
    lowest = rows[0]["total"]
    limit = _managers_limit(connection, event_id)
    final = {thread.id: thread.messages[-1].offer for thread in on_event}
    return [
        ComparedOffer.model_validate(
            {
                **row,
                "rank": rank,
                "supplier_name": row["name"],
                "offer": final[row["thread_id"]],
                "more_than_first": row["total"] - lowest,
                "more_than_first_pct": _pct(row["total"] - lowest, lowest),
                "needs_director": limit is not None and row["price"] > limit,
            }
        )
        for rank, row in enumerate(rows, start=1)
    ]


def are_nearly_tied(offers: list[ComparedOffer]) -> bool:
    """Return whether the first two offers are within 1% on total cost (POL-6.2)."""
    return len(offers) > 1 and offers[1].more_than_first <= NEAR_TIE * offers[0].total


def is_sole_source(on_event: list[Thread]) -> bool:
    """Return whether only one negotiation reached its end. Leaving others out doesn't hide it."""
    reached = (ThreadStatus.FINAL_OFFER, ThreadStatus.WALK_AWAY, ThreadStatus.WITHDRAWN)
    return sum(1 for thread in on_event if thread.status in reached) == 1


def recommendation_on(connection: Connection, event_id: str) -> Recommendation | None:
    """Return the analyst's recommendation, or None before there is one."""
    query = (
        select(recommendations, suppliers.c.name.label("supplier_name"))
        .outerjoin(suppliers)
        .where(recommendations.c.event_id == event_id)
    )
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        return None
    return Recommendation.model_validate({**row, "citations": cited(connection, row["citations"])})


def _managers_limit(connection: Connection, event_id: str) -> Decimal | None:
    """Return the approval limit of the category manager who asked for an event."""
    query = select(users.c.approval_limit_usd).join(events, events.c.requested_by == users.c.id)
    return connection.execute(query.where(events.c.id == event_id)).scalar_one()


def _pct(part: Decimal, whole: Decimal) -> Decimal:
    """Return a part as a percentage of the whole."""
    return (100 * part / whole).quantize(HUNDREDTH)
