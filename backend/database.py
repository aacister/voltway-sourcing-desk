"""The database engine: Supabase Postgres, or SQLite when DATABASE_URL is not set."""

import os
from typing import Any

from sqlalchemy import Engine, create_engine, event, make_url

SCHEMA = "sourcing"
SQLITE = "sqlite"
LOCAL_DATABASE = f"{SQLITE}:///sourcing.db"
MAX_CONNECTIONS = 4


def database_url() -> str:
    """Return the address of the database to use."""
    return os.environ.get("DATABASE_URL") or LOCAL_DATABASE


def create_database(address: str) -> Engine:
    """Return an engine for a Postgres or SQLite address."""
    url = make_url(address)
    limits = {"pool_size": MAX_CONNECTIONS, "max_overflow": 0}
    if url.get_backend_name() == SQLITE:
        no_schema = {"schema_translate_map": {SCHEMA: None}}
        engine = create_engine(url, execution_options=no_schema, **limits)
        event.listen(engine, "connect", _enforce_foreign_keys)
        return engine
    return create_engine(url.set(drivername="postgresql+psycopg"), **limits)


def _enforce_foreign_keys(connection: Any, _record: Any) -> None:
    """Make SQLite check foreign keys, as Postgres does."""
    connection.execute("PRAGMA foreign_keys = ON")
