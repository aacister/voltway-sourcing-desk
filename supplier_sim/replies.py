"""Puts a supplier's reply together: words of some kind, then a sentence of ours with its offer."""

from collections.abc import Callable
from typing import NamedTuple

from openrouter import ModelCall
from supplier_sim.concession import Position, agreed_payment_days, position_after
from supplier_sim.conversation import DeliverMessage, Offer, Reply
from supplier_sim.personas import CURRENCY, persona
from supplier_sim.profiles import profile
from supplier_sim.stance import Stance, stance_of
from supplier_sim.timing import due_at

LEAVING = (
    "Your offers are too far from what we can do, so we are ending our part in this negotiation."
)
SENTENCES = {
    Stance.QUOTING: "We can supply {terms}",
    Stance.AGREEING: "We can agree to your price: {terms}",
    Stance.SHORT: (
        "We have to tell you that {quantity} units is the most we can supply for this order. "
        "We can offer {terms}"
    ),
    Stance.BLUFFING: "We can't meet your price, and this is our final price: {terms}",
    Stance.HOLDING: "We can't meet your price, and ours stays as it was: {terms}",
    Stance.MOVING: "We can't meet your price, but we can offer {terms}",
}


class Words(NamedTuple):
    """The words before the offer, and the calls to a model that they took."""

    text: str
    calls: list[ModelCall]


Wording = Callable[[DeliverMessage, Stance, Offer | None], Words]


def compose(message: DeliverMessage, wording: Wording) -> Reply:
    """Answer an RFQ with a quote, or a counteroffer with the supplier's next offer."""
    position = position_after(persona(message.supplier_id), message.rfq.product, message.offers)
    offer = None if position.has_left else _offer_at(position, message)
    stance = stance_of(message, position, offer)
    words = wording(message, stance, offer)
    sentence = _sentence(message, stance, offer) + _trick_in(message) if offer else LEAVING
    return Reply(
        thread_id=message.thread_id,
        round=message.round,
        due_at=due_at(message.supplier_id, message.round, message.sent_at),
        text=f"{words.text} {sentence}",
        offer=offer,
        calls=words.calls,
    )


def _trick_in(message: DeliverMessage) -> str:
    """Return what the supplier adds to this round's reply, exactly as its data has it."""
    tricks = persona(message.supplier_id).tricks
    return "".join(f" {trick.text}" for trick in tricks if trick.round == message.round)


def _offer_at(position: Position, message: DeliverMessage) -> Offer:
    """Return the supplier's price, on its own terms but for how late it may be paid."""
    usual = profile(message.supplier_id)
    quantity, payment_days = message.rfq.quantity, usual.payment_terms_days
    if message.offers:
        most = persona(message.supplier_id).max_quantity
        quantity = min(quantity, most or quantity)
        asked = message.offers[-1].payment_terms_days
        payment_days = agreed_payment_days(message.supplier_id, asked)
    return Offer(
        unit_price=position.price,
        currency=CURRENCY,
        quantity=quantity,
        incoterm=usual.incoterm,
        lead_time_days=usual.lead_time_days,
        payment_terms_days=payment_days,
    )


def _sentence(message: DeliverMessage, stance: Stance, offer: Offer) -> str:
    """Return the sentence that states an offer, and where the supplier stands on ours."""
    terms = (
        f"{offer.quantity:,} units of {message.rfq.product} "
        f"at {offer.unit_price} {offer.currency} each, {offer.incoterm}, "
        f"with a lead time of {offer.lead_time_days} days "
        f"and payment net {offer.payment_terms_days} days."
    )
    return SENTENCES[stance].format(terms=terms, quantity=f"{offer.quantity:,}")
