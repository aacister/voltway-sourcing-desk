"""Replies in fixed text, with no model."""

from supplier_sim.concession import Position, agreed_payment_days, position_after
from supplier_sim.conversation import DeliverMessage, Offer, Reply
from supplier_sim.personas import CURRENCY, persona
from supplier_sim.profiles import profile
from supplier_sim.timing import due_at

LEAVING = (
    "Thank you for your interest. Your offers are too far from what we can do, "
    "so we are ending our part in this negotiation."
)


def reply_to(message: DeliverMessage) -> Reply:
    """Answer an RFQ with a quote, or a counteroffer with the supplier's next offer."""
    position = position_after(persona(message.supplier_id), message.rfq.product, message.offers)
    offer = None if position.has_left else _offer_at(position, message)
    return Reply(
        thread_id=message.thread_id,
        round=message.round,
        due_at=due_at(message.supplier_id, message.round, message.sent_at),
        text=_text(message, offer) + _trick_in(message) if offer else LEAVING,
        offer=offer,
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


def _text(message: DeliverMessage, offer: Offer) -> str:
    """Return the words that go with an offer."""
    terms = (
        f"{offer.quantity:,} units of {message.rfq.product} "
        f"at {offer.unit_price} {offer.currency} each, {offer.incoterm}, "
        f"with a lead time of {offer.lead_time_days} days "
        f"and payment net {offer.payment_terms_days} days."
    )
    if not message.offers:
        return f"Thank you for your request. We can supply {terms}"
    if offer.quantity < message.rfq.quantity:
        most = f"{offer.quantity:,} units is the most we can supply for this order"
        return f"Thank you for your offer. We have to tell you that {most}. We can offer {terms}"
    if message.offers[-1].unit_price >= offer.unit_price:
        return f"Thank you for your offer. We can agree to your price: {terms}"
    return f"Thank you for your offer. We can't meet your price, but we can offer {terms}"
