"""Tests of loading data/."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Engine, select

from backend.seed import rebuild
from backend.statuses import EventStatus
from backend.tables import events, purchase_orders, rfqs, users
from backend.tests.held_out import HELD_OUT

EVENTS = Path("data/events.json")
COUNTS = {
    "users": 4,
    "suppliers": 25,
    "purchase_orders": 1500,
    "products": 10,
    "sections": 37,
    "duty_rates": 23,
    "freight_rates": 168,
    "events": 6,
    "rfqs": 6,
    "threads": 0,
    "messages": 0,
    "moves": 0,
    "questions": 0,
    "submissions": 0,
    "shortlist_entries": 0,
    "cost_breakdowns": 0,
    "recommendations": 0,
    "awards": 0,
    "reviews": 0,
    "review_turns": 0,
    "model_calls": 0,
    "stops": 0,
    "test_events": 7,
    "test_awards": 8,
    "evaluations": 0,
    "evaluation_events": 0,
    "negotiation_scores": 0,
    "recommendation_scores": 0,
    "judge_grades": 0,
    "human_grades": 0,
}


def test_rebuilding_twice_gives_the_same_counts(engine: Engine) -> None:
    assert rebuild(engine, HELD_OUT) == COUNTS
    assert rebuild(engine, HELD_OUT) == COUNTS


def test_event_waits_for_its_rfq(seeded: Engine) -> None:
    query = select(events, rfqs).join(rfqs).where(events.c.id == "evt-001")
    with seeded.connect() as connection:
        event = connection.execute(query).mappings().one()
    assert event[events.c.status] == EventStatus.WAITING_FOR_RFQ_APPROVAL
    assert event[events.c.walk_away_cost_per_unit_usd] == Decimal("3.32")  # 2.95, and 12.4% more
    assert event[rfqs.c.quantity] == 300000
    assert event[rfqs.c.quote_deadline] == date(2027, 1, 25)
    assert event[rfqs.c.currency] == "USD"
    assert event[rfqs.c.approved_by] is None


def test_every_budget_rises_by_the_same_share_as_its_limits(seeded: Engine) -> None:
    """So an offer within an event's limit is within its budget."""
    on_price = {e["id"]: e for e in json.loads(EVENTS.read_text(encoding="utf-8"))}
    with seeded.connect() as connection:
        found = connection.execute(select(events)).mappings().all()
    assert len(found) == 6
    for event in found:
        before = on_price[event["id"]]
        limit = event["walk_away_cost_per_unit_usd"] / Decimal(before["walk_away_unit_price_usd"])
        assert limit > 1
        budget = event["budget_usd"] / Decimal(before["budget_usd"])
        assert budget == pytest.approx(limit, abs=Decimal("0.002")), event["id"]


def test_missing_values_stay_missing(seeded: Engine) -> None:
    not_arrived = select(purchase_orders).where(purchase_orders.c.delivered_on.is_(None))
    director = select(users.c.approval_limit_usd).where(users.c.role == "procurement_director")
    with seeded.connect() as connection:
        orders = connection.execute(not_arrived).all()
        assert connection.execute(director).scalar_one() is None
    assert len(orders) == 73
    assert all(order.units_rejected is None for order in orders)
