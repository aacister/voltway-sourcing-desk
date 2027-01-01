"""Takes the agents' turn on a whole event, from wherever it was left."""

import logging
from functools import cache
from threading import Lock

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot

from agents import api
from agents.checkpoints import open_checkpoints
from agents.graph import EventState, build_sourcing
from agents.one_at_a_time import alone_on
from agents.tracing import traced

WORK_FAILED = "The agents ran into a problem they couldn't work around."

log = logging.getLogger(__name__)
_lock = Lock()


def carry_on_event(run_id: str) -> None:
    """Take the agents' turn on an event. The backend may ask again at any time without harm."""
    with alone_on(run_id) as is_alone:
        if not is_alone:
            return
        try:
            work = api.get_event_work(run_id)
            if work.is_agents_turn:
                _take_turn(run_id, work)
        except api.BackendUnavailable as error:
            log.warning("The backend is unavailable, and will ask again: %r", error)


@cache
def get_graph() -> CompiledStateGraph[EventState]:
    """Return the sourcing graph, made once."""
    return build_sourcing(open_checkpoints())


def _take_turn(run_id: str, work: api.EventWork) -> None:
    """Run the graph until it waits. Stop the event if that goes wrong."""
    with _lock:
        graph = get_graph()
    name = f"{work.step.capitalize()} {work.title}"
    config = traced(work.event_id, name, work.may_trace)
    config["configurable"] = {"thread_id": run_id}
    try:
        graph.invoke(_next_step(graph.get_state(config), run_id, work), config, durability="sync")
    except api.BackendUnavailable:
        raise
    except Exception:
        log.exception("Work on event %s stopped", work.event_id)
        api.stop_event_work(run_id, work.turn, WORK_FAILED)


def _next_step(
    saved: StateSnapshot, run_id: str, work: api.EventWork
) -> Command[None] | EventState | None:
    """Return what to give the graph. The backend, not the checkpoint, says whose turn it is."""
    if saved.interrupts and saved.values["turn"] != work.turn:
        return Command(resume={"step": work.step, "turn": work.turn})
    if saved.next and not saved.interrupts and saved.values["turn"] == work.turn:
        return None  # Finishes what was cut short
    return EventState(run_id=run_id, step=work.step, turn=work.turn)
