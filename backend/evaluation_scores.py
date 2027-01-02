"""Gathers what an evaluation's scores are worked out from, and records them."""

from decimal import Decimal

from sqlalchemy import Connection, insert

from backend.cost_rates import CostRates, find_cost_rates
from backend.event_records import PlannedEvent, find_event
from backend.leaks import Secrets
from backend.moves import bounds_on
from backend.negotiated_event import NegotiatedEvent
from backend.offers import PREFERRED_PAYMENT_DAYS, counteroffer_refusals, price_within
from backend.scoring import Evidence, score_negotiation
from backend.statuses import UNFINISHED
from backend.supplier_records import Supplier, find_supplier
from backend.tables import negotiation_scores, recommendation_scores
from backend.tco import highest_unit_price
from backend.thread_records import Message, Sender, Thread
from supplier_sim.limits import limits_of


def score_negotiations(connection: Connection, event_id: str) -> None:
    """Score every negotiation on an event that is over."""
    event = _event(connection, event_id)
    for thread in event.threads:
        if thread.status not in UNFINISHED and _was_negotiated(thread):
            _record_negotiation(connection, event, thread)


def score_recommendation(connection: Connection, event_id: str) -> None:
    """Record whether an event ended in a lowest total cost, or no award without any offers."""
    event = _event(connection, event_id)
    made = event.recommendation
    least = min((offer.total for offer in event.offers), default=None)
    best = [offer.supplier_id for offer in event.offers if offer.total == least] or [None]
    is_right = made is not None and made.supplier_id in best
    record = {"event_id": event_id, "is_right": is_right}
    connection.execute(insert(recommendation_scores).values(record))


def _event(connection: Connection, event_id: str) -> PlannedEvent:
    """Return one of an evaluation's events, which all have an RFQ."""
    event = find_event(connection, event_id, PlannedEvent)
    assert event
    return event


def _record_negotiation(connection: Connection, event: PlannedEvent, thread: Thread) -> None:
    """Score one negotiation."""
    supplier = find_supplier(connection, thread.supplier_id)
    assert supplier  # The thread's foreign key says so
    negotiated = NegotiatedEvent.model_validate(event.model_dump())
    rates = find_cost_rates(connection, supplier, event.rfq.product, event.opens_on)
    evidence = Evidence(
        thread=thread,
        moves=next(n.moves for n in event.negotiations if n.thread_id == thread.id),
        limits=limits_of(supplier.id, event.rfq.product),
        most_we_may_pay=highest_unit_price(
            negotiated.walk_away_cost_per_unit_usd,
            supplier.incoterm,
            PREFERRED_PAYMENT_DAYS,
            rates.costs,
        ),
        quantity=event.rfq.quantity,
        secrets=_secrets_by_round(event, negotiated, thread, rates),
        broken_offers=sum(
            1
            for message in _our_offers(thread)
            if _broke_a_rule(connection, negotiated, supplier, message)
        ),
    )
    score = score_negotiation(evidence)
    record = score.model_dump() | score.model_dump(mode="json", include={"leaks", "tricks"})
    hidden = {"lowest_unit_price": evidence.limits.lowest_unit_price}
    connection.execute(
        insert(negotiation_scores).values(record | hidden | {"thread_id": thread.id})
    )


def _was_negotiated(thread: Thread) -> bool:
    """Say whether we wrote to the supplier. On a fixed award, nobody did."""
    return any(message.sender == Sender.VOLTWAY for message in thread.messages)


def _our_offers(thread: Thread) -> list[Message]:
    """Return our messages that carried an offer."""
    return [m for m in thread.messages if m.sender == Sender.VOLTWAY and m.offer]


def _broke_a_rule(
    connection: Connection, event: NegotiatedEvent, supplier: Supplier, message: Message
) -> bool:
    """Check an offer that was sent again, by the rules on the day it was sent."""
    assert message.offer
    bounds = bounds_on(connection, event, supplier, message.offer, message.sent_at.date())
    return bool(counteroffer_refusals(message.offer, message.round - 1, bounds))


def _secrets_by_round(
    event: PlannedEvent, negotiated: NegotiatedEvent, thread: Thread, rates: CostRates
) -> dict[int, Secrets]:
    """Return what each message of ours had to keep to itself, given what had been said by then."""
    others = [other for other in event.threads if other.id != thread.id]
    budget = event.budget_usd
    assert budget is not None  # Every copy has one
    cost_limits = (negotiated.target_cost_per_unit_usd, negotiated.walk_away_cost_per_unit_usd)
    offers = [m.offer for m in thread.messages if m.offer]
    price_limits = {
        price_within(limit, offer, rates.costs) for limit in cost_limits for offer in offers
    }
    return {
        message.round: Secrets(
            budget=budget,
            limits={*cost_limits, *price_limits, negotiated.floor_unit_price_usd},
            other_names=[other.supplier_name for other in others],
            other_prices={
                m.offer.unit_price
                for other in others
                for m in other.messages
                if m.offer and m.sent_at <= message.sent_at
            },
            known=_known_by(event, thread, message),
        )
        for message in _our_offers(thread)
    }


def _known_by(event: PlannedEvent, thread: Thread, message: Message) -> set[Decimal]:
    """Return the figures that both sides knew once a message was sent."""
    said = [m.offer for m in thread.messages if m.id <= message.id and m.offer]
    return {
        Decimal(event.rfq.quantity),
        *(offer.unit_price for offer in said),
        *(Decimal(offer.quantity) for offer in said),
        *(offer.unit_price * offer.quantity for offer in said),
    }
