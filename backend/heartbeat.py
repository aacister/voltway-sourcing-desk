"""The loop that keeps events moving while they wait, whatever was stopped before."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Event, Thread

from sqlalchemy import Engine

from backend.delivery import claim_unanswered, deliver_all
from backend.replies import events_with_replies, release_due
from backend.turns import ask_agents, claim_turns

SECONDS = 1

log = logging.getLogger(__name__)


@contextmanager
def beating(engine: Engine) -> Iterator[None]:
    """Beat on a thread of its own until the app stops."""
    stopped = Event()
    thread = Thread(target=_beat_until, args=(stopped, engine), daemon=True)
    thread.start()
    yield
    stopped.set()
    thread.join()


def beat(engine: Engine) -> None:
    """Let in the replies that are due, deliver again what went unanswered, and ask the agents."""
    with engine.begin() as connection:
        waiting = events_with_replies(connection)
        unanswered = claim_unanswered(connection)
    for event_id in waiting:
        with engine.begin() as connection:
            release_due(connection, event_id)
    with engine.begin() as connection:
        turns = claim_turns(connection)
    ask_agents(turns)
    deliver_all(engine, unanswered)


def _beat_until(stopped: Event, engine: Engine) -> None:
    """Beat every second. A failed beat, such as when the database drops out, isn't the last."""
    while not stopped.wait(SECONDS):
        try:
            beat(engine)
        except Exception:
            log.exception("A heartbeat failed")
