"""Duty and freight to the US, as they stand on a date."""

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Connection, Table, select

from backend.tables import duty_rates, freight_rates, suppliers


class DutyRate(BaseModel):
    """What the US charges on goods from a country, as a percentage of their price."""

    duty_rate_pct: Decimal
    effective_from: date


class FreightRate(BaseModel):
    """What shipping from a country costs, and how long it takes."""

    usd_per_kg: Decimal
    transit_days: int
    effective_from: date


def find_duty_rate(connection: Connection, category: str, origin: str, on: date) -> DutyRate:
    """Return the duty on a category's goods from a country."""
    row = _latest(connection, duty_rates, on, category=category, origin=origin)
    return DutyRate.model_validate(row)


def find_freight_rate(connection: Connection, origin: str, on: date) -> FreightRate:
    """Return the freight from a country."""
    return FreightRate.model_validate(_latest(connection, freight_rates, on, origin=origin))


def find_transit_days(connection: Connection, supplier_id: str, on: date) -> int:
    """Return how long goods from a supplier take to arrive."""
    country = select(suppliers.c.country).where(suppliers.c.id == supplier_id)
    origin = connection.execute(country).scalar_one()
    return find_freight_rate(connection, origin, on).transit_days


def _latest(connection: Connection, table: Table, on: date, **wanted: str) -> Any:
    """Return the last rate to take effect by a date."""
    query = (
        select(table)
        .filter_by(**wanted)
        .where(table.c.effective_from <= on)
        .order_by(table.c.effective_from.desc())
        .limit(1)
    )
    return connection.execute(query).mappings().one()
