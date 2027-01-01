"""The messages that pass between the Sourcing Desk and a supplier."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from openrouter import ModelCall


class Rfq(BaseModel):
    """The parts of an RFQ that a scripted supplier reads."""

    product: str
    quantity: int


class Offer(BaseModel):
    """What one side offers, beside the text that says it."""

    unit_price: Decimal
    currency: str
    quantity: int
    incoterm: str
    lead_time_days: int
    payment_terms_days: int


class DeliverMessage(BaseModel):
    """A message from Voltway to one supplier."""

    operation: Literal["deliver_message"]
    thread_id: int
    round: int
    sent_at: datetime
    supplier_id: str
    text: str
    rfq: Rfq
    offers: list[Offer]  # Ours so far, this message's last. None yet with an RFQ


class Reply(BaseModel):
    """A supplier's reply to one round, with the simulated time it is due.

    One without an offer ends the negotiation.
    """

    thread_id: int
    round: int
    due_at: datetime
    text: str
    offer: Offer | None
    calls: list[ModelCall] = []  # To the model that worded it
