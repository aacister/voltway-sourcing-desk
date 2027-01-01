"""Everything a negotiator may know. The one place that decides it."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from backend.cost_rates import CostRates
from backend.negotiated_event import NegotiatedEvent
from backend.offers import (
    INCOTERMS,
    LAST_ROUND,
    MAX_PAYMENT_DAYS,
    MIN_PAYMENT_DAYS,
    PREFERRED_PAYMENT_DAYS,
    longest_lead_time,
    price_within,
)
from backend.rfq_message import RfqForSuppliers, rfq_for_suppliers
from backend.statuses import ThreadStatus
from backend.thread_records import Offer, Sender, Thread


class Said(BaseModel):
    """One message on the thread."""

    round: int
    sender: Sender
    text: str
    offer: Offer | None


class Targets(BaseModel):
    """The prices to negotiate within. A supplier may never learn them.

    The first two come from the event's limits on total cost, on the supplier's latest terms.
    """

    target_unit_price: Decimal
    walk_away_unit_price: Decimal
    floor_unit_price: Decimal


class TradingRoom(BaseModel):
    """The terms that may be traded."""

    min_payment_days: int = MIN_PAYMENT_DAYS
    preferred_payment_days: int = PREFERRED_PAYMENT_DAYS
    max_payment_days: int = MAX_PAYMENT_DAYS
    incoterms: tuple[str, ...] = INCOTERMS
    max_lead_time_days: int


class NegotiationInput(BaseModel):
    """What one negotiator knows. It never holds the budget, or anything of another supplier's."""

    event_id: str
    supplier_name: str
    is_negotiators_turn: bool
    today: date
    round: int  # The one the supplier has answered
    last_round: int = LAST_ROUND
    rfq: RfqForSuppliers
    targets: Targets
    trading_room: TradingRoom
    messages: list[Said]


def negotiation_input(event: NegotiatedEvent, thread: Thread, rates: CostRates) -> NegotiationInput:
    """Return what the negotiator on one thread may know."""
    today = event.clock.time.date()
    latest = next(m.offer for m in reversed(thread.messages) if m.offer)
    transit_days = rates.freight.transit_days
    return NegotiationInput(
        event_id=event.id,
        supplier_name=thread.supplier_name,
        is_negotiators_turn=thread.status == ThreadStatus.NEGOTIATING,
        today=today,
        round=thread.messages[-1].round,
        rfq=rfq_for_suppliers(event.rfq),
        targets=Targets(
            target_unit_price=price_within(event.target_cost_per_unit_usd, latest, rates.costs),
            walk_away_unit_price=price_within(
                event.walk_away_cost_per_unit_usd, latest, rates.costs
            ),
            floor_unit_price=event.floor_unit_price_usd,
        ),
        trading_room=TradingRoom(
            max_lead_time_days=longest_lead_time(today, event.rfq.delivery_by, transit_days)
        ),
        messages=[
            Said.model_validate(message.model_dump(include=set(Said.model_fields)))
            for message in thread.messages
        ],
    )
