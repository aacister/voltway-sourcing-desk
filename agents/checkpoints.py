"""Where the graphs save their state: Postgres, or SQLite as the backend does."""

import os
import sqlite3
from functools import cache
from threading import Lock

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

SCHEMA = "sourcing_agents"  # Apart from public, which Supabase offers through its public API
SQLITE = "sqlite:///"
LOCAL_DATABASE = f"{SQLITE}sourcing.db"
MAX_CONNECTIONS = 4

_lock = Lock()


def open_checkpoints() -> BaseCheckpointSaver[str]:
    """Return the one saver for every graph."""
    with _lock:
        return _open()


@cache
def _open() -> BaseCheckpointSaver[str]:
    """Open the saver for the database in DATABASE_URL, with its tables ready."""
    address = os.environ.get("DATABASE_URL") or LOCAL_DATABASE
    if address.startswith(SQLITE):
        file = address.removeprefix(SQLITE)
        return SqliteSaver(sqlite3.connect(file, check_same_thread=False))
    return _open_postgres(address)


def _open_postgres(address: str) -> PostgresSaver:
    """Return a saver on a pool of its own, in its own schema."""
    pool = ConnectionPool[Connection[DictRow]](
        address,
        min_size=1,
        max_size=MAX_CONNECTIONS,
        kwargs={
            "autocommit": True,
            "row_factory": dict_row,
            "options": f"-c search_path={SCHEMA}",
        },
        check=ConnectionPool.check_connection,  # pyright: ignore[reportArgumentType]
        open=True,
    )
    with pool.connection() as connection:
        connection.execute(f"create schema if not exists {SCHEMA}")
    saver = PostgresSaver(pool)
    saver.setup()
    return saver
