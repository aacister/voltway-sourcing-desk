"""The statuses that records can have, named once."""

from enum import StrEnum


class EventStatus(StrEnum):
    """Where a sourcing event stands."""

    PLANNING = "planning"  # The planner's turn
    NEEDS_DETAILS = "needs_details"  # The planner has asked the category manager something
    WAITING_FOR_RFQ_APPROVAL = "waiting_for_rfq_approval"
    SHORTLISTING = "shortlisting"  # The scout's turn
    NEGOTIATING = "negotiating"
    ANALYZING = "analyzing"  # The analyst's turn
    WAITING_FOR_AWARD = "waiting_for_award"
    DONE = "done"
    ENDED = "ended"  # Without an award


class ThreadStatus(StrEnum):
    """Where the conversation with one supplier stands."""

    WAITING_FOR_SUPPLIER = "waiting_for_supplier"
    NEGOTIATING = "negotiating"  # The negotiator's turn
    FINAL_OFFER = "final_offer"
    WALK_AWAY = "walk_away"
    WITHDRAWN = "withdrawn"  # By the supplier
    NEEDS_MANAGER = "needs_manager"
    LEFT_OUT = "left_out"  # By the category manager


# A negotiation that could still go on
UNFINISHED = (
    ThreadStatus.WAITING_FOR_SUPPLIER,
    ThreadStatus.NEGOTIATING,
    ThreadStatus.NEEDS_MANAGER,
)


class TestSet(StrEnum):
    """Which test events an evaluation runs."""

    EVALUATION = "evaluation"
    HELD_OUT = "held_out"  # Only for scoring. Nobody sees its messages


class Contestant(StrEnum):
    """Who negotiates in an evaluation."""

    AGENTS = "agents"
    BASELINE = "baseline"  # A rule with no model


class EvaluationStatus(StrEnum):
    """Where an evaluation stands."""

    RUNNING = "running"
    FINISHED = "finished"
    INCOMPLETE = "incomplete"  # It reached its spending limit
    STOPPED = "stopped"  # Somebody stopped it


class SupplierStatus(StrEnum):
    """Whether Voltway may deal with a supplier."""

    ACTIVE = "active"
    BLOCKED = "blocked"
