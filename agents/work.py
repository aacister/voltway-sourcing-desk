"""Carries on with a negotiation from wherever it was left."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from threading import Lock

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot

from agents import api
from agents.checkpoints import open_checkpoints
from agents.negotiation import State, build_negotiation, first_state
from agents.tracing import traced

WORK_FAILED = "The negotiator ran into a problem it couldn't work around."

log = logging.getLogger(__name__)
_lock = Lock()
_in_progress: set[str] = set()


def carry_on(negotiation_id: str) -> None:
    """Take a negotiation's turn. The backend may ask again at any time without harm."""
    with _alone_on(negotiation_id) as is_alone:
        if not is_alone:
            return
        try:
            negotiation = api.get_negotiation(negotiation_id)
            if negotiation.is_negotiators_turn:
                _take_turn(negotiation_id, negotiation)
        except api.BackendUnavailable as error:
            log.warning("The backend is unavailable, and will ask again: %r", error)


@cache
def get_graph() -> CompiledStateGraph[State]:
    """Return the negotiation graph, made once."""
    return build_negotiation(open_checkpoints())


@contextmanager
def _alone_on(negotiation_id: str) -> Iterator[bool]:
    """Say whether nothing else is working on a negotiation, and keep it so."""
    with _lock:
        is_alone = negotiation_id not in _in_progress
        _in_progress.add(negotiation_id)
    try:
        yield is_alone
    finally:
        if is_alone:
            _in_progress.remove(negotiation_id)


def _take_turn(negotiation_id: str, negotiation: api.Negotiation) -> None:
    """Run the graph until it waits or ends. Stop the negotiation if that goes wrong."""
    try:
        _run(negotiation_id, negotiation)
    except api.BackendUnavailable:
        raise
    except Exception:
        log.exception("Negotiation %s stopped", negotiation_id)
        api.record_stop(negotiation_id, negotiation.round, WORK_FAILED)


def _run(negotiation_id: str, negotiation: api.Negotiation) -> None:
    """Run the graph from its last checkpoint."""
    with _lock:
        graph = get_graph()
    config = traced(negotiation.event_id, f"Negotiation with {negotiation.supplier_name}")
    config["configurable"] = {"thread_id": negotiation_id}
    saved = graph.get_state(config)
    if _awaited_round(saved) > negotiation.round:
        return  # This request is older than the graph's last move
    if saved.next == ("stop",):  # It died while stopping, and the manager may have tried again
        _ask_afresh(graph, config)
        saved = graph.get_state(config)
    step = _next_step(saved, negotiation_id, negotiation.round)
    try:
        graph.invoke(step, config, durability="sync")
    except api.BackendUnavailable:
        raise
    except Exception:
        _ask_afresh(graph, config)  # Or trying again would only repeat what failed
        raise


def _ask_afresh(graph: CompiledStateGraph[State], config: RunnableConfig) -> None:
    """Make the graph's next step to ask the model again, as when the manager says carry on."""
    graph.update_state(config, {"failures": 0}, as_node="wait_for_manager")


def _awaited_round(saved: StateSnapshot) -> int:
    """Return the round whose answer the graph waits for, or 0 if it isn't waiting."""
    return saved.interrupts[0].value if saved.interrupts else 0


def _next_step(
    saved: StateSnapshot, negotiation_id: str, answered_round: int
) -> Command[None] | State | None:
    """Return what to give the graph. The backend, not the checkpoint, says which round it is.

    A second copy of the agents, as when a new version starts, may have saved an older checkpoint
    or one that has ended.
    """
    if saved.interrupts:
        return Command(resume=answered_round)
    if saved.next and saved.values["round"] == answered_round:
        return None  # Finishes what was cut short
    return first_state(negotiation_id, answered_round)
