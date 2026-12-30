"""Tests of the engine and the exact decimal column."""

from decimal import Decimal

import pytest
from sqlalchemy import Engine, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import QueuePool

from backend import clock
from backend.database import LOCAL_DATABASE, MAX_CONNECTIONS, create_database, database_url
from backend.tables import events, metadata, rfqs, users


def test_address_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://somewhere/db")
    assert database_url() == "postgresql://somewhere/db"
    monkeypatch.setenv("DATABASE_URL", "")
    assert database_url() == LOCAL_DATABASE
    monkeypatch.delenv("DATABASE_URL")
    assert database_url() == LOCAL_DATABASE


def test_postgres_uses_psycopg_with_few_connections() -> None:
    engine = create_database("postgresql://user:pass@localhost/db")
    assert engine.driver == "psycopg"
    assert isinstance(engine.pool, QueuePool)
    assert engine.pool.size() == MAX_CONNECTIONS
    assert engine.pool._max_overflow == 0


@pytest.mark.parametrize("amount", ["0.10", "885000.00", "2.955"])
def test_money_is_exact(engine: Engine, amount: str) -> None:
    metadata.create_all(engine)
    user = {"id": "a", "name": "A", "email": "a@voltway.example", "role": "category_manager"}
    with engine.begin() as connection:
        connection.execute(
            insert(users).values(**user, categories=[], approval_limit_usd=Decimal(amount))
        )
        stored = connection.execute(select(users.c.approval_limit_usd)).scalar_one()
    assert isinstance(stored, Decimal)
    assert str(stored) == amount


def test_times_keep_their_time_zone(seeded: Engine) -> None:
    approved_at = clock.now()
    with seeded.begin() as connection:
        connection.execute(rfqs.update().values(approved_at=approved_at))
        stored = connection.execute(select(rfqs.c.approved_at)).scalars().first()
    assert stored == approved_at


def test_sqlite_checks_foreign_keys(seeded: Engine) -> None:
    with seeded.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(events.update().values(requested_by="nobody"))
