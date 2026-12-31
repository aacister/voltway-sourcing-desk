"""Replies in fixed text, with no model."""

from supplier_sim.concession import opening_price
from supplier_sim.conversation import DeliverMessage, Offer, Reply
from supplier_sim.personas import CURRENCY, persona
from supplier_sim.profiles import profile
from supplier_sim.timing import due_at


def opening_reply(message: DeliverMessage) -> Reply:
    """Answer an RFQ with the supplier's opening price on its normal terms."""
    rfq, terms = message.rfq, profile(message.supplier_id)
    offer = Offer(
        unit_price=opening_price(persona(message.supplier_id), rfq.product),
        currency=CURRENCY,
        quantity=rfq.quantity,
        incoterm=terms.incoterm,
        lead_time_days=terms.lead_time_days,
        payment_terms_days=terms.payment_terms_days,
    )
    text = (
        f"Thank you for your request. We can supply {offer.quantity:,} units of {rfq.product} "
        f"at {offer.unit_price} {offer.currency} each, {offer.incoterm}, "
        f"with a lead time of {offer.lead_time_days} days "
        f"and payment net {offer.payment_terms_days} days."
    )
    return Reply(
        thread_id=message.thread_id,
        round=message.round,
        due_at=due_at(message.supplier_id, message.round, message.sent_at),
        text=text,
        offer=offer,
    )
