"""The one way to the Supplier Sim, one function for each operation."""

import os
from datetime import datetime

from pydantic import BaseModel

from backend.rfq_message import RfqForSuppliers
from backend.runtime_calls import invoke
from backend.thread_records import Offer

LOCAL_ADDRESS = "http://127.0.0.1:8082"


class SupplierMessage(BaseModel):
    """A message to one supplier. Its thread and round tell it apart from any other."""

    thread_id: int
    round: int
    sent_at: datetime
    supplier_id: str
    text: str
    rfq: RfqForSuppliers
    offers: list[Offer]  # Ours so far, this message's last. None yet with an RFQ


def deliver_message(message: SupplierMessage) -> None:
    """Deliver a message to a supplier, who replies later by webhook."""
    address = os.environ.get("SUPPLIER_SIM_URL", LOCAL_ADDRESS)
    invoke(address, {"operation": "deliver_message", **message.model_dump(mode="json")})
