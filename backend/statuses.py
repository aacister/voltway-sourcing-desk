"""The statuses that records can have, named once."""

from enum import StrEnum


class EventStatus(StrEnum):
    """Where a sourcing event stands."""

    WAITING_FOR_RFQ_APPROVAL = "waiting_for_rfq_approval"
    NEGOTIATING = "negotiating"


class ThreadStatus(StrEnum):
    """Where the conversation with one supplier stands."""

    WAITING_FOR_SUPPLIER = "waiting_for_supplier"
    QUOTED = "quoted"
    NEGOTIATING = "negotiating"  # The negotiator's turn
    FINAL_OFFER = "final_offer"
    WALK_AWAY = "walk_away"
    NEEDS_MANAGER = "needs_manager"


# Where a thread with a negotiation on it stands until the negotiation ends or stops
RUNNING = (ThreadStatus.NEGOTIATING, ThreadStatus.WAITING_FOR_SUPPLIER)


class SupplierStatus(StrEnum):
    """Whether Voltway may deal with a supplier."""

    ACTIVE = "active"
    BLOCKED = "blocked"
