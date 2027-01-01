"""Tests of who may be invited."""

from typing import Any

import pytest

from backend.eligibility import Need, needs_risk_reason, refusals
from backend.statuses import SupplierStatus
from backend.supplier_records import Ratings, Supplier

NEED = Need("motors", 500, ["EN 15194"], days_to_deliver=60)
TRANSIT_DAYS = 30  # With the lead time below, exactly enough


def supplier(**changes: Any) -> Supplier:
    """Return a supplier that qualifies, with any details changed."""
    details = {
        "id": "a",
        "name": "A",
        "category": "motors",
        "city": "B",
        "country": "DE",
        "currency": "EUR",
        "incoterm": "DAP",
        "certifications": ["EN 15194"],
        "monthly_capacity": 9000,
        "min_order_quantity": 500,
        "lead_time_days": 30,
        "payment_terms_days": 45,
        "defect_rate_pct": "0.20",
        "risk_score": 59,
        "status": SupplierStatus.ACTIVE,
        "supplier_since": 2020,
        "ratings": Ratings(quality=4, delivery=4, communication=4),
        "contact_email": "sales@a.example",
    }
    return Supplier.model_validate(details | changes)


def test_a_supplier_that_meets_the_need_qualifies() -> None:
    assert refusals(supplier(), NEED, TRANSIT_DAYS) == []


@pytest.mark.parametrize(
    ("changes", "section"),
    [
        ({"status": SupplierStatus.BLOCKED}, "POL-3.3"),
        ({"category": "tires"}, "POL-3.2"),
        ({"certifications": ["ISO 9001"]}, "POL-2.3"),
        ({"min_order_quantity": 501}, "POL-3.2"),
        ({"lead_time_days": 31}, "POL-3.2"),
    ],
)
def test_each_rule_names_its_section(changes: dict[str, Any], section: str) -> None:
    assert [r.section for r in refusals(supplier(**changes), NEED, TRANSIT_DAYS)] == [section]


def test_high_risk_starts_at_60() -> None:
    assert not needs_risk_reason(supplier(risk_score=59))
    assert needs_risk_reason(supplier(risk_score=60))
