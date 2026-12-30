"""An RFQ as suppliers see it. The one place that decides what leaves Voltway."""

from datetime import date
from typing import Any

from pydantic import BaseModel

from backend.event_records import Rfq


class RfqForSuppliers(BaseModel):
    """Everything an RFQ tells a supplier (POL-2.1). It never holds a budget, a limit or a name."""

    product: str
    specs: dict[str, Any]
    quantity: int
    required_certifications: list[str]
    ship_to: str
    delivery_by: date
    quote_deadline: date
    payment_terms_days: int
    currency: str


def rfq_for_suppliers(rfq: Rfq) -> RfqForSuppliers:
    """Return only what suppliers may see."""
    return RfqForSuppliers.model_validate(rfq.model_dump(include=set(RfqForSuppliers.model_fields)))


def rfq_text(rfq: RfqForSuppliers) -> str:
    """Return the message that goes with an RFQ, the same for every supplier (POL-3.4)."""
    return (
        f"Voltway invites you to quote for {rfq.quantity:,} units of {rfq.product}, "
        f"certified to {', '.join(rfq.required_certifications)}, "
        f"delivered to {rfq.ship_to} by {rfq.delivery_by}. "
        f"Our preferred payment terms are net {rfq.payment_terms_days} days. "
        f"Please send your unit price in {rfq.currency} by {rfq.quote_deadline}."
    )
