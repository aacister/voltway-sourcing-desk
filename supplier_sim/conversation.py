"""The messages that pass between the Sourcing Desk and a supplier."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class Rfq(BaseModel):
    """The parts of an RFQ that a scripted supplier reads."""

    product: str
    quantity: int


class DeliverMessage(BaseModel):
    """A message from Voltway to one supplier."""

    operation: Literal["deliver_message"]
    thread_id: int
    supplier_id: str
    text: str
    rfq: Rfq


class Offer(BaseModel):
    """What the supplier offers, beside the text that says it."""

    unit_price: Decimal
    currency: str
    quantity: int
    incoterm: str
    lead_time_days: int
    payment_terms_days: int


class Reply(BaseModel):
    """A supplier's reply on its thread."""

    thread_id: int
    text: str
    offer: Offer
