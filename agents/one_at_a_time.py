"""Keeps two requests for the same work from doing it at once."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

_lock = Lock()
_in_progress: set[str] = set()


@contextmanager
def alone_on(id_: str) -> Iterator[bool]:
    """Say whether nothing else is working on something, and keep it so."""
    with _lock:
        is_alone = id_ not in _in_progress
        _in_progress.add(id_)
    try:
        yield is_alone
    finally:
        if is_alone:
            _in_progress.remove(id_)
