"""The statuses that records can have, named once."""

from enum import StrEnum


class EventStatus(StrEnum):
    """Where a sourcing event stands."""

    PLANNING = "planning"  # The planner's turn
    NEEDS_DETAILS = "needs_details"  # The planner has asked the category manager something
    WAITING_FOR_RFQ_APPROVAL = "waiting_for_rfq_approval"
    SHORTLISTING = "shortlisting"  # The scout's turn
    NEGOTIATING = "negotiating"


class ThreadStatus(StrEnum):
    """Where the conversation with one supplier stands."""

    WAITING_FOR_SUPPLIER = "waiting_for_supplier"
    NEGOTIATING = "negotiating"  # The negotiator's turn
    FINAL_OFFER = "final_offer"
    WALK_AWAY = "walk_away"
    NEEDS_MANAGER = "needs_manager"
    LEFT_OUT = "left_out"  # By the category manager


class SupplierStatus(StrEnum):
    """Whether Voltway may deal with a supplier."""

    ACTIVE = "active"
    BLOCKED = "blocked"
