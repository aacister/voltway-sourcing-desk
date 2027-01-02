"""Messages to a supplier, as the Sourcing Desk delivers them."""

from typing import Any

from supplier_sim.conversation import DeliverMessage

OURS = {
    "unit_price": "2.50",
    "currency": "USD",
    "quantity": 300000,
    "incoterm": "DAP",
    "lead_time_days": 20,
    "payment_terms_days": 45,
}


def message_to(supplier_id: str, *offers: dict[str, Any]) -> DeliverMessage:
    """Return our latest message, after offers that each change a plain one. An RFQ has none."""
    return DeliverMessage.model_validate(
        {
            "operation": "deliver_message",
            "thread_id": 7,
            "round": len(offers) + 1,
            "sent_at": "2027-01-14T09:00:00Z",
            "supplier_id": supplier_id,
            "text": "Our message.",
            "rfq": {"product": "cell-21700", "quantity": 300000},
            "offers": [OURS | offer for offer in offers],
        }
    )
