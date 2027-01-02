"""Everything a specialist in the review of an award may know. The one place that decides it.

None of it holds the budget, a price limit or a negotiator's reason. What belongs to one
specialist reaches another only through what the review has said.
"""

from dataclasses import asdict
from datetime import date
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import Connection

from backend.comparison_records import ComparedOffer
from backend.event_records import PlannedEvent
from backend.order_records import orders_from
from backend.policy_records import Section, sections_under
from backend.review_records import FinishedTurn, Handover, next_specialist
from backend.rfq_message import RfqForSuppliers, rfq_for_suppliers
from backend.spend import late_pct, rejected_pct
from backend.statuses import Specialist
from backend.supplier_records import Ratings, find_supplier
from backend.tco import Costs, tipping_points
from backend.thread_records import Offer

MAX_TURNS = 8
REVIEW_POLICY = ("POL-1.3", "POL-3.", "POL-6.")


class OfferMade(BaseModel):
    """A final offer, as every specialist sees it."""

    supplier_id: str
    supplier_name: str
    offer: Offer


class AnalystsAdvice(BaseModel):
    """What the analyst recommended."""

    supplier_id: str | None
    explanation: str


class SaidBefore(BaseModel):
    """An earlier turn of the review."""

    turn: int
    specialist: Specialist
    finding: str
    citations: list[str]
    handed_over: Handover | None


class SpecialistInput(BaseModel):
    """What every specialist knows."""

    rfq: RfqForSuppliers
    offers: list[OfferMade]
    recommendation: AnalystsAdvice
    said: list[SaidBefore]
    asked_of_you: str | None  # Nothing on the first turn
    turns_left: int  # This one included
    yet_to_speak: list[Specialist]  # Apart from the one whose turn it is


class CostRecord(BaseModel):
    """An offer's total cost in US dollars, with every part and rate."""

    rank: int
    supplier_id: str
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


class OrderChanges(BaseModel):
    """The rate of the first offer, each on its own, above which the second costs less."""

    first: str
    second: str
    defect_rate_pct: Decimal
    duty_rate_pct: Decimal
    freight_usd_per_kg: Decimal | None


class CostInput(SpecialistInput):
    """What the cost specialist knows."""

    costs: list[CostRecord]  # The lowest total first
    order_changes_at: OrderChanges | None  # None with one offer


class RiskRecord(BaseModel):
    """How a supplier has done, and how we rate it."""

    supplier_id: str
    supplier_since: int
    ratings: Ratings
    defect_rate_pct: Decimal
    risk_score: int
    order_count: int
    late_pct: Decimal | None
    rejected_pct: Decimal | None


class SupplierRiskInput(SpecialistInput):
    """What the supplier risk specialist knows."""

    records: list[RiskRecord]


class PolicyInput(SpecialistInput):
    """What the policy specialist knows."""

    policy: list[Section]
    is_sole_source: bool
    needs_director: list[str]  # Suppliers whose price is over the category manager's limit


def specialist_input(
    connection: Connection, event: PlannedEvent, said: list[FinishedTurn]
) -> CostInput | SupplierRiskInput | PolicyInput:
    """Return what the specialist whose turn it is may know."""
    specialist = next_specialist(said)
    shared = _shared(event, said, specialist).model_dump()
    match specialist:
        case Specialist.COST:
            return CostInput(
                **shared,
                costs=[CostRecord.model_validate(offer.model_dump()) for offer in event.offers],
                order_changes_at=_order_changes(event.offers),
            )
        case Specialist.SUPPLIER_RISK:
            records = [_risk_record(connection, offer.supplier_id) for offer in event.offers]
            return SupplierRiskInput(**shared, records=records)
        case Specialist.POLICY:
            return PolicyInput(
                **shared,
                policy=sections_under(connection, *REVIEW_POLICY),
                is_sole_source=event.is_sole_source,
                needs_director=[o.supplier_id for o in event.offers if o.needs_director],
            )


def _shared(
    event: PlannedEvent, said: list[FinishedTurn], specialist: Specialist
) -> SpecialistInput:
    """Return what every specialist knows."""
    assert event.recommendation  # A review starts with one
    spoke = {each.specialist for each in said}
    return SpecialistInput(
        rfq=rfq_for_suppliers(event.rfq),
        offers=[OfferMade.model_validate(offer.model_dump()) for offer in event.offers],
        recommendation=AnalystsAdvice.model_validate(event.recommendation.model_dump()),
        said=[
            SaidBefore(
                turn=each.turn,
                specialist=each.specialist,
                finding=each.work.finding,
                citations=each.work.citations,
                handed_over=each.work.handover,
            )
            for each in said
        ],
        asked_of_you=said[-1].work.handover.question if said and said[-1].work.handover else None,
        turns_left=MAX_TURNS - len(said),
        yet_to_speak=[each for each in Specialist if each not in spoke | {specialist}],
    )


def _order_changes(offers: list[ComparedOffer]) -> OrderChanges | None:
    """Return what would put the second offer ahead of the first."""
    if len(offers) < 2:
        return None
    first, second = offers[:2]
    points = tipping_points(*((each.offer, _costs_of(each)) for each in (first, second)))
    return OrderChanges(first=first.supplier_id, second=second.supplier_id, **asdict(points))


def _costs_of(offer: ComparedOffer) -> Costs:
    """Return the rates that an offer's total was worked out from."""
    return Costs(
        chargeable_weight_kg=offer.chargeable_weight_kg,
        freight_usd_per_kg=offer.freight_usd_per_kg,
        duty_rate_pct=offer.duty_rate_pct,
        defect_rate_pct=offer.defect_rate_pct,
    )


def _risk_record(connection: Connection, supplier_id: str) -> RiskRecord:
    """Return a supplier's record with our history of it."""
    supplier = find_supplier(connection, supplier_id)
    assert supplier  # The thread's foreign key says so
    past = orders_from(connection, supplier_id)
    return RiskRecord(
        supplier_id=supplier_id,
        order_count=len(past),
        late_pct=late_pct(past),
        rejected_pct=rejected_pct(past),
        **supplier.model_dump(
            include={"supplier_since", "ratings", "defect_rate_pct", "risk_score"}
        ),
    )
