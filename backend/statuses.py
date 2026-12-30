"""The statuses that records can have, named once."""

from enum import StrEnum


class EventStatus(StrEnum):
    """Where a sourcing event stands."""

    WAITING_FOR_RFQ_APPROVAL = "waiting_for_rfq_approval"


class SupplierStatus(StrEnum):
    """Whether Voltway may deal with a supplier."""

    ACTIVE = "active"
    BLOCKED = "blocked"
