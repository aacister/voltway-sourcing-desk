"""Everything the agents that work on a whole event may know. The one place that decides it."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import Connection

from backend.comparison_records import ComparedOffer
from backend.eligibility import MAX_SUPPLIERS, MIN_SUPPLIERS
from backend.event_records import Event, PlannedEvent
from backend.fairness import MIN_DAYS_TO_QUOTE
from backend.market_rates import find_transit_days
from backend.order_records import orders_from
from backend.policy_records import Section, sections_under
from backend.rfq_message import RfqForSuppliers, rfq_for_suppliers
from backend.shortlists import qualifying_for
from backend.spend import average_price_by_year, late_pct, rejected_pct
from backend.statuses import ThreadStatus
from backend.supplier_records import Ratings, Supplier, find_supplier
from backend.thread_records import Sender, Thread

DELIVERY_PLACE = "Columbus, Ohio, US"  # Where goods go unless a request says otherwise
PLANNING_POLICY = ("POL-2.", "POL-3.", "POL-5.")
SPEC_LIBRARY = "SPEC-"
SCOUTING_POLICY = ("POL-3.",)
ANALYSIS_POLICY = ("POL-1.3", "POL-3.2", "POL-6.")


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


class History(BaseModel):
    """Our orders with a supplier, in figures."""

    order_count: int
    late_pct: Decimal | None
    rejected_pct: Decimal | None
    average_price_usd_by_year: dict[int, Decimal]  # Of the product in the RFQ


class SupplierFacts(BaseModel):
    """A supplier's record, with our history of it."""

    supplier_id: str
    name: str
    country: str
    certifications: list[str]
    monthly_capacity: int
    min_order_quantity: int
    lead_time_days: int
    transit_days: int
    payment_terms_days: int
    defect_rate_pct: Decimal
    risk_score: int
    supplier_since: int
    ratings: Ratings
    history: History


class ScoutInput(BaseModel):
    """What the scout knows. It never holds the budget or a price limit."""

    rfq: RfqForSuppliers
    fewest: int
    most: int = MAX_SUPPLIERS
    suppliers: list[SupplierFacts]
    policy: list[Section]


def scout_input(connection: Connection, event: PlannedEvent) -> ScoutInput:
    """Return what the scout may know."""
    qualifying = [c.supplier for c in qualifying_for(connection, event)]
    return ScoutInput(
        rfq=rfq_for_suppliers(event.rfq),
        fewest=min(MIN_SUPPLIERS, len(qualifying)),
        suppliers=[_facts_on(connection, event, supplier) for supplier in qualifying],
        policy=sections_under(connection, *SCOUTING_POLICY),
    )


def _facts_on(connection: Connection, event: PlannedEvent, supplier: Supplier) -> SupplierFacts:
    """Return a supplier's record with our history of it."""
    past = orders_from(connection, supplier.id)
    same_product = [order for order in past if order.product == event.rfq.product]
    history = History(
        order_count=len(past),
        late_pct=late_pct(past),
        rejected_pct=rejected_pct(past),
        average_price_usd_by_year=average_price_by_year(same_product),
    )
    record = supplier.model_dump(include=set(SupplierFacts.model_fields))
    transit_days = find_transit_days(connection, supplier.id, event.clock.time.date())
    return SupplierFacts(
        supplier_id=supplier.id, transit_days=transit_days, history=history, **record
    )


class FinalOffer(BaseModel):
    """A final offer with its total cost, and its supplier's record."""

    cost: ComparedOffer
    supplier: SupplierFacts


class WithoutOffer(BaseModel):
    """A supplier whose negotiation ended with no final offer."""

    supplier_name: str
    outcome: ThreadStatus
    last_asked_unit_price: Decimal | None


class AnalystInput(BaseModel):
    """What the analyst knows. It never holds the budget, a price limit or a negotiator's reason."""

    rfq: RfqForSuppliers
    offers: list[FinalOffer]  # The lowest total cost first
    is_near_tie: bool
    is_sole_source: bool
    without_offer: list[WithoutOffer]
    policy: list[Section]


def analyst_input(connection: Connection, event: PlannedEvent) -> AnalystInput:
    """Return what the analyst may know."""
    offers: list[FinalOffer] = []
    for cost in event.offers:
        supplier = find_supplier(connection, cost.supplier_id)
        assert supplier  # The thread's foreign key says so
        offers.append(FinalOffer(cost=cost, supplier=_facts_on(connection, event, supplier)))
    return AnalystInput(
        rfq=rfq_for_suppliers(event.rfq),
        offers=offers,
        is_near_tie=event.is_near_tie,
        is_sole_source=event.is_sole_source,
        without_offer=[
            WithoutOffer(
                supplier_name=thread.supplier_name,
                outcome=thread.status,
                last_asked_unit_price=_last_asked(thread),
            )
            for thread in event.threads
            if thread.status != ThreadStatus.FINAL_OFFER
        ],
        policy=sections_under(connection, *ANALYSIS_POLICY),
    )


def _last_asked(thread: Thread) -> Decimal | None:
    """Return the last price that a supplier asked, if it ever quoted."""
    asked = [m.offer.unit_price for m in thread.messages if m.sender == Sender.SUPPLIER and m.offer]
    return asked[-1] if asked else None
