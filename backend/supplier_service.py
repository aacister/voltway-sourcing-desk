"""The one way to the Supplier Sim, one function for each operation."""

import os

from pydantic import BaseModel

from backend.rfq_message import RfqForSuppliers
from backend.runtime_calls import invoke

LOCAL_ADDRESS = "http://127.0.0.1:8082"


class SupplierMessage(BaseModel):
    """A message to one supplier."""

    thread_id: int
    supplier_id: str
    text: str
    rfq: RfqForSuppliers


def deliver_message(message: SupplierMessage) -> None:
    """Deliver a message to a supplier, who replies later by webhook."""
    address = os.environ.get("SUPPLIER_SIM_URL", LOCAL_ADDRESS)
    invoke(address, {"operation": "deliver_message", **message.model_dump(mode="json")})
