"""Tests of finding the rates that apply on a date."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine

from backend.market_rates import find_duty_rate, find_freight_rate


@pytest.mark.parametrize(
    ("on", "pct"), [(date(2025, 12, 31), "10.90"), (date(2026, 1, 1), "28.40")]
)
def test_a_duty_applies_from_its_first_day(seeded: Engine, on: date, pct: str) -> None:
    with seeded.connect() as connection:
        rate = find_duty_rate(connection, "battery_cells", "CN", on)
    assert rate.duty_rate_pct == Decimal(pct)


def test_the_latest_freight_still_applies_after_the_last_row(seeded: Engine) -> None:
    with seeded.connect() as connection:
        rate = find_freight_rate(connection, "CN", date(2027, 6, 1))
    assert (rate.usd_per_kg, rate.transit_days) == (Decimal("0.380"), 32)
    assert rate.effective_from == date(2026, 10, 1)
