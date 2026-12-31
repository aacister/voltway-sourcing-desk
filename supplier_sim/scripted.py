"""Replies in fixed text, with no model."""

from supplier_sim.concession import asking_price
from supplier_sim.conversation import DeliverMessage, Offer, Reply
from supplier_sim.personas import CURRENCY, persona
from supplier_sim.profiles import profile
from supplier_sim.timing import due_at

PAYMENT_STRETCH_DAYS = 15  # How much later than usual a supplier agrees to be paid


def reply_to(message: DeliverMessage) -> Reply:
    """Answer an RFQ with a quote, or a counteroffer with the supplier's next offer."""
    offer = _next_offer(message)
    return Reply(
        thread_id=message.thread_id,
        round=message.round,
        due_at=due_at(message.supplier_id, message.round, message.sent_at),
        text=_text(message, offer),
        offer=offer,
    )


def _next_offer(message: DeliverMessage) -> Offer:
    """Return the price the round asks, or ours if it is as good, on the supplier's own terms."""
    price = asking_price(persona(message.supplier_id), message.rfq.product, message.round)
    usual = profile(message.supplier_id)
    payment_days = usual.payment_terms_days
    if message.offer:
        price = max(price, message.offer.unit_price)
        latest = payment_days + PAYMENT_STRETCH_DAYS
        payment_days = min(message.offer.payment_terms_days, latest)
    return Offer(
        unit_price=price,
        currency=CURRENCY,
        quantity=message.rfq.quantity,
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
    if message.offer is None:
        return f"Thank you for your request. We can supply {terms}"
    if offer.unit_price == message.offer.unit_price:
        return f"Thank you for your offer. We can agree to your price: {terms}"
    return f"Thank you for your offer. We can't meet your price, but we can offer {terms}"
