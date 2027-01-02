"""Carries on with the review of an award from wherever it was left."""

import logging
from functools import cache
from threading import Lock

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import StateSnapshot

from agents import api
from agents.award_review import MovedOn, ReviewState, build_award_review
from agents.checkpoints import open_checkpoints
from agents.one_at_a_time import alone_on
from agents.tracing import traced

WORK_FAILED = "The review ran into a problem it couldn't work around."

log = logging.getLogger(__name__)
_lock = Lock()


def carry_on_review(review_id: str) -> None:
    """Take a review to its end. The backend may ask again at any time without harm."""
    with alone_on(review_id) as is_alone:
        if not is_alone:
            return
        try:
            work = api.get_review_work(review_id)
            if work.is_agents_turn:
                _run(review_id, work)
        except api.BackendUnavailable as error:
            log.warning("The backend is unavailable, and will ask again: %r", error)


@cache
def get_graph() -> CompiledStateGraph[ReviewState]:
    """Return the award review graph, made once."""
    return build_award_review(open_checkpoints())


def _run(review_id: str, work: api.ReviewWork) -> None:
    """Run the graph until the review ends or stops. Stop the review if that goes wrong."""
    with _lock:
        graph = get_graph()
    config = traced(work.event_id, f"Award review of {work.title}", may_trace=True)
    config["configurable"] = {"thread_id": review_id}
    try:
        graph.invoke(
            _next_step(graph.get_state(config), review_id, work), config, durability="sync"
        )
    except api.BackendUnavailable:
        raise
    except MovedOn:
        log.info("The review of event %s moved on without this copy", work.event_id)
    except Exception:
        log.exception("The review of event %s stopped", work.event_id)
        now = api.get_review_work(review_id)
        api.stop_review(review_id, api.ReviewTurn(turn=now.turn, run=work.run), WORK_FAILED)


def _next_step(saved: StateSnapshot, review_id: str, work: api.ReviewWork) -> ReviewState | None:
    """Return what to give the graph. The backend, not the checkpoint, says whose turn it is."""
    step = ReviewState(
        review_id=review_id, run=work.run, turn=work.turn, specialist=work.specialist
    )
    return None if saved.next and saved.values == step else step  # None finishes what was cut short
