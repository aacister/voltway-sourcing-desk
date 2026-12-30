"""Where a sourcing event stands."""

from enum import StrEnum


class EventStatus(StrEnum):
    """An event's status."""

    WAITING_FOR_RFQ_APPROVAL = "waiting_for_rfq_approval"
