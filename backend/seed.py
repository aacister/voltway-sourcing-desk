"""Rebuild the database from data/ and context/. Run with npm run seed."""

import json
import os
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import Column, Connection, Date, Engine, Table, func, insert, select
from sqlalchemy.schema import CreateSchema

from backend.auth_users import admin_client, save_users
from backend.clock import Speed
from backend.context_files import read_products, read_sections
from backend.database import SCHEMA, SQLITE, create_database, database_url
from backend.rfq_rules import CURRENCY
from backend.statuses import EventStatus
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
    users,
)

DATA = Path(__file__).parent.parent / "data"
RFQ_PAYMENT_TERMS_DAYS = 45  # The preferred terms in POL-5.1
OPENING_TIME = time(9, tzinfo=UTC)

Row = dict[str, Any]


def rebuild(engine: Engine) -> dict[str, int]:
    """Drop, recreate and load the app's tables, and return each table's row count."""
    with engine.begin() as connection:
        if engine.dialect.name != SQLITE:
            connection.execute(CreateSchema(SCHEMA, if_not_exists=True))
        metadata.drop_all(connection)
        metadata.create_all(connection)
        _load_data(connection)
        return {
            table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
            for table in metadata.sorted_tables
        }


def _load_data(connection: Connection) -> None:
    """Load every file, in an order that satisfies the foreign keys."""
    seeded_events = _read("events.json")
    terms = {
        "payment_terms_days": RFQ_PAYMENT_TERMS_DAYS,
        "currency": CURRENCY,
        "citations": [],
    }
    _insert(connection, users, _read("users.json"))
    _insert(connection, suppliers, _read("suppliers.json"))
    _insert(connection, purchase_orders, _read("spend.json"))
    _insert(connection, products, read_products())
    _insert(connection, sections, read_sections())
    _insert(connection, duty_rates, _read("market/duty_rates.json"))
    _insert(connection, freight_rates, _read("market/freight_rates.json"))
    _insert(
        connection, events, [e | _as_planned(e) | _limits(connection, e) for e in seeded_events]
    )
    _insert(connection, rfqs, [e | terms | {"event_id": e["id"]} for e in seeded_events])


def _as_planned(event: Row) -> Row:
    """Return where an event stands once it has an RFQ, its clock still on the morning it opens."""
    opens = datetime.combine(date.fromisoformat(event["opens_on"]), OPENING_TIME)
    return {
        "status": EventStatus.WAITING_FOR_RFQ_APPROVAL,
        "run_id": str(uuid4()),
        "turn": 0,
        "is_stopped": False,
        "clock_time": opens,
        "clock_speed": Speed.A_WEEK_IN_15_SECONDS,
    }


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


def _read(name: str) -> list[Row]:
    """Return the records in one of the data files."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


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
    for name, count in rebuild(create_database(database_url())).items():
        print(f"{name}: {count}")
    emails = [user["email"] for user in _read("users.json")]
    with admin_client() as client:
        save_users(client, emails, os.environ["USER_PASSWORD"])
    print(f"sign-ins: {len(emails)}")


if __name__ == "__main__":
    main()
