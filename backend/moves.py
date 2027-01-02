"""A negotiator's moves: checked against the rules, recorded once, and carried out."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, NamedTuple

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import Connection, insert, select, update

from backend.clock import now
from backend.comparisons import compare_when_over
from backend.cost_rates import find_cost_rates
from backend.eligibility import blocked_refusal
from backend.event_clock import settle_clock
from backend.negotiated_event import NegotiatedEvent
from backend.offers import Bounds, counteroffer_refusals, final_offer_refusals, price_within
from backend.refusal import Refusal
from backend.statuses import ThreadStatus
from backend.supplier_records import Supplier, find_supplier
from backend.tables import messages, moves, stops, threads
from backend.thread_records import Offer, Sender, Thread, offer_columns

CENT = Decimal("0.01")
REFUSALS_BEFORE_STOPPING = 2

# Only what the database can't hold is turned away here. The rules in offers.py judge the rest
LARGEST_DAYS = 2**31 - 1
Days = Annotated[int, Field(ge=-LARGEST_DAYS, le=LARGEST_DAYS)]


class Counteroffer(BaseModel):
    """An offer of ours, to the cent, with the argument for it. The RFQ decides the rest of it."""

    kind: Literal["counteroffer"]
    text: str
    unit_price: Annotated[Decimal, Field(max_digits=12)]
    incoterm: str
    lead_time_days: Days
    payment_terms_days: Days


class FinalOffer(BaseModel):
    """Takes the supplier's latest offer to the category manager. It accepts nothing."""

    kind: Literal["final_offer"]


class WalkAway(BaseModel):
    """Recommends walking away."""

    kind: Literal["walk_away"]


class Move(BaseModel):
    """What the negotiator decided after a round's answer, and why. The reason is ours alone."""

    round: int
    attempt: int
    reason: str
    decision: Annotated[Counteroffer | FinalOffer | WalkAway, Field(discriminator="kind")]


class Outcome(NamedTuple):
    """What came of a move: the rules it broke, or the message to deliver."""

    refusal: str | None = None
    is_stopped: bool = False
    message_id: int | None = None


def make_move(
    connection: Connection, event: NegotiatedEvent, thread: Thread, move: Move
) -> Outcome:
    """Record a move and carry it out, or refuse it. The same move again changes nothing."""
    earlier = _refusals_by_attempt(connection, thread.id, move.round)
    if move.attempt in earlier:
        return _outcome(earlier, move.attempt)
    if thread.status != ThreadStatus.NEGOTIATING or move.round != thread.messages[-1].round:
        raise HTTPException(status.HTTP_409_CONFLICT, "It isn't the negotiator's turn.")

    decision = move.decision
    ours = our_offer(decision, event) if isinstance(decision, Counteroffer) else None
    broken = [] if isinstance(decision, WalkAway) else broken_rules(connection, event, thread, ours)
    refusal = " ".join(map(str, broken)) or None
    _record(connection, event, thread, move, ours, refusal)
    if refusal:
        outcome = _outcome(earlier | {move.attempt: refusal}, move.attempt)
        if outcome.is_stopped:
            stop(connection, event, thread, f"Two moves in a row broke a rule. {refusal}")
        return outcome
    if isinstance(decision, Counteroffer) and ours:
        return Outcome(message_id=_send(connection, event, thread, decision.text, ours))
    _end_turn(connection, event, thread, ThreadStatus(decision.kind))
    compare_when_over(connection, event.id)
    return Outcome()


def stop(connection: Connection, event: NegotiatedEvent, thread: Thread, reason: str) -> None:
    """Stop a negotiation on the negotiator's turn, until the manager lets it carry on."""
    if _end_turn(connection, event, thread, ThreadStatus.NEEDS_MANAGER):
        record = {
            "event_id": event.id,
            "thread_id": thread.id,
            "reason": reason,
            "stopped_at": event.clock.time,
        }
        connection.execute(insert(stops).values(record))


def offer_text(offer: Offer) -> str:
    """Return the sentence that states our offer, so that words and record always agree."""
    return (
        f"We propose {offer.quantity:,} units at {offer.unit_price} {offer.currency} each, "
        f"{offer.incoterm}, with a lead time of {offer.lead_time_days} days "
        f"and payment net {offer.payment_terms_days} days, subject to approval."
    )


def our_offer(decision: Counteroffer, event: NegotiatedEvent) -> Offer:
    """Return the offer in a counteroffer, for the RFQ's quantity and in its currency."""
    return Offer(
        unit_price=decision.unit_price.quantize(CENT),
        currency=event.rfq.currency,
        quantity=event.rfq.quantity,
        incoterm=decision.incoterm,
        lead_time_days=decision.lead_time_days,
        payment_terms_days=decision.payment_terms_days,
    )


def _refusals_by_attempt(
    connection: Connection, thread_id: int, answered_round: int
) -> dict[int, str | None]:
    """Return each attempt already made after a round's answer, with its refusal if it had one."""
    query = select(moves.c.attempt, moves.c.refusal).where(
        moves.c.thread_id == thread_id, moves.c.round == answered_round
    )
    return {attempt: refusal for attempt, refusal in connection.execute(query)}


def _outcome(refusals: dict[int, str | None], attempt: int) -> Outcome:
    """Return what came of an attempt. Every second refusal in a round stops the negotiation."""
    refusal = refusals[attempt]
    so_far = sum(1 for made, refused in refusals.items() if refused and made <= attempt)
    return Outcome(refusal, bool(refusal) and so_far % REFUSALS_BEFORE_STOPPING == 0)


def broken_rules(
    connection: Connection, event: NegotiatedEvent, thread: Thread, ours: Offer | None
) -> list[Refusal]:
    """Return every rule broken by our offer, or by taking the supplier's as its final one."""
    supplier = find_supplier(connection, thread.supplier_id)
    assert supplier  # The thread's foreign key says so
    if blocked := blocked_refusal(supplier):
        return [blocked]
    answer = thread.messages[-1]
    judged = ours or answer.offer
    assert judged  # A supplier that offers nothing has left, so it is nobody's turn
    bounds = bounds_on(connection, event, supplier, judged, event.clock.time.date())
    if ours:
        return counteroffer_refusals(ours, answer.round, bounds)
    return final_offer_refusals(judged, bounds)


def bounds_on(
    connection: Connection, event: NegotiatedEvent, supplier: Supplier, judged: Offer, today: date
) -> Bounds:
    """Return what an event allows a supplier's offer, or ours to it, on a date."""
    rates = find_cost_rates(connection, supplier, event.rfq.product, today)
    return Bounds(
        walk_away_unit_price=price_within(event.walk_away_cost_per_unit_usd, judged, rates.costs),
        floor_unit_price=event.floor_unit_price_usd,
        currency=event.rfq.currency,
        quantity=event.rfq.quantity,
        today=today,
        delivery_by=event.rfq.delivery_by,
        transit_days=rates.freight.transit_days,
    )


def _record(
    connection: Connection,
    event: NegotiatedEvent,
    thread: Thread,
    move: Move,
    ours: Offer | None,
    refusal: str | None,
) -> None:
    """Record a move, whether or not it is refused."""
    connection.execute(
        insert(moves).values(
            thread_id=thread.id,
            round=move.round,
            attempt=move.attempt,
            kind=move.decision.kind,
            reason=move.reason,
            refusal=refusal,
            decided_at=event.clock.time,
            **(offer_columns(ours) if ours else {}),
        )
    )


def _end_turn(
    connection: Connection, event: NegotiatedEvent, thread: Thread, to: ThreadStatus
) -> bool:
    """Move a thread on from the negotiator's turn, if it is one. Return whether it was."""
    settle_clock(connection, event.id)
    its_turn = (threads.c.id == thread.id, threads.c.status == ThreadStatus.NEGOTIATING)
    ended = update(threads).where(*its_turn).values(status=to)
    return connection.execute(ended).rowcount == 1


def _send(
    connection: Connection, event: NegotiatedEvent, thread: Thread, words: str, offer: Offer
) -> int:
    """Write the next round's message, and return its id for delivery."""
    _end_turn(connection, event, thread, ThreadStatus.WAITING_FOR_SUPPLIER)
    written = insert(messages).values(
        thread_id=thread.id,
        round=thread.messages[-1].round + 1,
        sender=Sender.VOLTWAY,
        text=f"{words}\n\n{offer_text(offer)}",
        sent_at=event.clock.time,
        tried_at=now(),
        delivered=False,
        **offer_columns(offer),
    )
    return connection.execute(written.returning(messages.c.id)).scalar_one()
