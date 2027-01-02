"""The rule that the agents are compared with, "split the difference". It uses no model."""

from decimal import Decimal

from sqlalchemy import Column, ColumnElement, Connection, Engine, select

from backend import moves
from backend.cost_rates import find_cost_rates
from backend.delivery import deliver_all
from backend.event_lock import lock_event
from backend.event_records import PlannedEvent, find_event
from backend.negotiated_event import NegotiatedEvent, read_negotiated_event
from backend.offers import LAST_ROUND, PREFERRED_PAYMENT_DAYS, longest_lead_time, price_within
from backend.recommendations import RECOMMENDATION, Recommended, record_recommendation
from backend.statuses import Contestant, EventStatus, ThreadStatus
from backend.supplier_records import find_supplier
from backend.tables import evaluation_events, evaluations, events, threads
from backend.thread_records import Offer, Sender, Thread, read_thread

ONLY_TRY = 1
REASON = "Split the difference."
WORDS = "Thank you for your offer. We would like to meet you halfway."
RECOMMENDED = "It has the lowest total cost."
NO_AWARD = "There are no final offers."


def is_baselines(event_id: Column[str]) -> ColumnElement[bool]:
    """Say whether the baseline plays on an event, in place of the agents."""
    played = select(evaluation_events.c.event_id).join(evaluations)
    return event_id.in_(played.where(evaluations.c.contestant == Contestant.BASELINE))


def play(engine: Engine) -> None:
    """Take every turn that is the baseline's, each in a transaction of its own."""
    negotiating = select(threads.c.event_id, threads.c.id).where(
        threads.c.status == ThreadStatus.NEGOTIATING, is_baselines(threads.c.event_id)
    )
    analyzing = select(events.c.id).where(
        events.c.status == EventStatus.ANALYZING, is_baselines(events.c.id)
    )
    with engine.begin() as connection:
        turns = connection.execute(negotiating).all()
        over = connection.execute(analyzing).scalars().all()
    written: list[int | None] = []
    for event_id, thread_id in turns:
        with engine.begin() as connection:
            written.append(_move(connection, event_id, thread_id))
    deliver_all(engine, [message_id for message_id in written if message_id])
    for event_id in over:
        with engine.begin() as connection:
            _recommend(connection, event_id)


def _move(connection: Connection, event_id: str, thread_id: int) -> int | None:
    """Make the next move on a negotiation, and return the message to deliver, if any."""
    lock_event(connection, event_id)
    event = read_negotiated_event(connection, event_id)
    thread = read_thread(connection, thread_id)
    if thread.status != ThreadStatus.NEGOTIATING:
        return None  # Moved on since the turn was found
    decision = _decide(connection, event, thread)
    ours = moves.our_offer(decision, event) if isinstance(decision, moves.Counteroffer) else None
    if moves.broken_rules(connection, event, thread, ours):
        decision = moves.WalkAway(kind="walk_away")
    move = moves.Move(
        round=thread.messages[-1].round, attempt=ONLY_TRY, reason=REASON, decision=decision
    )
    return moves.make_move(connection, event, thread, move).message_id


def _decide(
    connection: Connection, event: NegotiatedEvent, thread: Thread
) -> moves.Counteroffer | moves.FinalOffer:
    """Take the supplier's offer once it meets ours or the rounds run out, or else go halfway."""
    asked = thread.messages[-1].offer
    assert asked  # A supplier that offers nothing has left
    ours = next((m.offer for m in reversed(thread.messages) if m.sender == Sender.VOLTWAY), None)
    has_met = ours is not None and asked.unit_price <= ours.unit_price
    if has_met or thread.messages[-1].round == LAST_ROUND:
        return moves.FinalOffer(kind="final_offer")
    return _counteroffer(connection, event, thread.supplier_id, asked, ours)


def _counteroffer(
    connection: Connection,
    event: NegotiatedEvent,
    supplier_id: str,
    asked: Offer,
    ours: Offer | None,
) -> moves.Counteroffer:
    """Return the target price at first, and then halfway between both prices, within limits."""
    supplier = find_supplier(connection, supplier_id)
    assert supplier  # The thread's foreign key says so
    today = event.clock.time.date()
    rates = find_cost_rates(connection, supplier, event.rfq.product, today)
    terms = asked.model_copy(update={"payment_terms_days": PREFERRED_PAYMENT_DAYS})
    target = price_within(event.target_cost_per_unit_usd, terms, rates.costs)
    most = price_within(event.walk_away_cost_per_unit_usd, terms, rates.costs)
    wanted = (ours.unit_price + asked.unit_price) / 2 if ours else target
    price = min(max(wanted, event.floor_unit_price_usd), most, asked.unit_price)
    longest = longest_lead_time(today, event.rfq.delivery_by, rates.freight.transit_days)
    return moves.Counteroffer(
        kind="counteroffer",
        text=WORDS,
        unit_price=price.quantize(Decimal("0.01")),
        incoterm=asked.incoterm,
        lead_time_days=min(asked.lead_time_days, longest),
        payment_terms_days=PREFERRED_PAYMENT_DAYS,
    )


def _recommend(connection: Connection, event_id: str) -> None:
    """Recommend the lowest total cost, or no award without any final offer."""
    lock_event(connection, event_id)
    event = find_event(connection, event_id, PlannedEvent)
    assert event  # Only one with an RFQ has negotiations
    if event.status != EventStatus.ANALYZING:
        return  # The evaluation was stopped since the turn was found
    lowest = event.offers[0].supplier_id if event.offers else None
    made = Recommended(
        supplier_id=lowest,
        explanation=RECOMMENDED if lowest else NO_AWARD,
        citations=[RECOMMENDATION],
    )
    record_recommendation(connection, event_id, made)
