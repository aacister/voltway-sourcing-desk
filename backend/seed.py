"""Rebuild the database from data/ and context/. Run with npm run seed."""

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import Column, Connection, Date, Engine, Table, func, insert, select
from sqlalchemy.schema import CreateSchema

from backend.auth_users import admin_client, save_users
from backend.context_files import read_products, read_sections
from backend.database import SCHEMA, SQLITE, create_database, database_url
from backend.planned_events import waiting_for_approval
from backend.rfq_rules import CURRENCY
from backend.statuses import TestSet
from backend.suggested_prices import paid_lately, with_usual_extras
from backend.tables import (
    Exact,
    duty_rates,
    events,
    freight_rates,
    metadata,
    products,
    purchase_orders,
    rfqs,
    sections,
    suppliers,
    test_awards,
    test_events,
    users,
)

DATA = Path(__file__).parent.parent / "data"
EVENTS = DATA / "events.json"
AWARDS = DATA / "evals" / "awards.json"
HELD_OUT = DATA / "evals" / "held_out" / "events.json"
RFQ_PAYMENT_TERMS_DAYS = 45  # The preferred terms in POL-5.1

Row = dict[str, Any]


def rebuild(engine: Engine, held_out: Path) -> dict[str, int]:
    """Drop, recreate and load the app's tables, and return each table's row count.

    Tests pass a made-up held-out file, as only seeding for real may open the real one.
    """
    with engine.begin() as connection:
        if engine.dialect.name != SQLITE:
            connection.execute(CreateSchema(SCHEMA, if_not_exists=True))
        metadata.drop_all(connection)
        metadata.create_all(connection)
        _load_data(connection, held_out)
        return {
            table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
            for table in metadata.sorted_tables
        }


def _load_data(connection: Connection, held_out: Path) -> None:
    """Load every file, in an order that satisfies the foreign keys."""
    seeded_events = _read(EVENTS)
    test_sets = ((TestSet.EVALUATION, EVENTS), (TestSet.HELD_OUT, held_out))
    terms = {
        "payment_terms_days": RFQ_PAYMENT_TERMS_DAYS,
        "currency": CURRENCY,
        "citations": [],
    }
    _insert(connection, users, _read(DATA / "users.json"))
    _insert(connection, suppliers, _read(DATA / "suppliers.json"))
    _insert(connection, purchase_orders, _read(DATA / "spend.json"))
    _insert(connection, products, read_products())
    _insert(connection, sections, read_sections())
    _insert(connection, duty_rates, _read(DATA / "market/duty_rates.json"))
    _insert(connection, freight_rates, _read(DATA / "market/freight_rates.json"))
    _insert(
        connection,
        events,
        [
            e | waiting_for_approval(date.fromisoformat(e["opens_on"])) | _limits(connection, e)
            for e in seeded_events
        ],
    )
    for name, file in test_sets:
        copied = [e | terms | {"set": name} | _limits(connection, e) for e in _read(file)]
        _insert(connection, test_events, copied)
    _insert(connection, test_awards, _read(AWARDS))
    _insert(connection, rfqs, [e | terms | {"event_id": e["id"]} for e in seeded_events])


def _limits(connection: Connection, event: Row) -> Row:
    """Return an event's limits and budget on total cost. The file's are on price alone."""
    paid = paid_lately(connection, event["product"], date.fromisoformat(event["opens_on"]))
    assert paid  # Every seeded event is for a product that Voltway buys regularly
    on_price = {
        "target_cost_per_unit_usd": "target_unit_price_usd",
        "walk_away_cost_per_unit_usd": "walk_away_unit_price_usd",
        "budget_usd": "budget_usd",
    }
    return {
        name: str(with_usual_extras(Decimal(event[before]), paid))
        for name, before in on_price.items()
    }


def _read(file: Path) -> list[Row]:
    """Return the records in a data file."""
    return json.loads(file.read_text(encoding="utf-8"))


def _insert(connection: Connection, table: Table, records: list[Row]) -> None:
    """Insert each record's values for the table's columns."""
    connection.execute(insert(table), [_row(table, record) for record in records])


def _row(table: Table, record: Row) -> Row:
    """Return the record's values for the table's columns, with dates and decimals parsed."""
    return {
        column.name: _parse(column, record[column.name])
        for column in table.columns
        if column.name in record
    }


def _parse(column: Column[Any], value: Any) -> Any:
    """Turn JSON text into the Python type the column takes."""
    if value is None:
        return None
    if isinstance(column.type, Exact):
        return Decimal(value)
    if isinstance(column.type, Date):
        return date.fromisoformat(value)
    return value


def main() -> None:
    """Rebuild the database, then set up the users' sign-ins."""
    for name, count in rebuild(create_database(database_url()), HELD_OUT).items():
        print(f"{name}: {count}")
    emails = [user["email"] for user in _read(DATA / "users.json")]
    with admin_client() as client:
        save_users(client, emails, os.environ["USER_PASSWORD"])
    print(f"sign-ins: {len(emails)}")


if __name__ == "__main__":
    main()
