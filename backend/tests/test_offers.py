"""Tests of the rules on offers."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from backend.offers import Bounds, counteroffer_refusals, final_offer_refusals, price_within
from backend.tco import Costs
from backend.thread_records import Offer

BOUNDS = Bounds(
    walk_away_unit_price=Decimal("2.95"),
    floor_unit_price=Decimal("1.90"),
    currency="USD",
    quantity=300000,
    today=date(2027, 1, 14),
    delivery_by=date(2027, 5, 31),
    transit_days=32,
)


def _offer(**changes: Any) -> Offer:
    """Return an offer that breaks no rule, with any changes."""
    offer = {
        "unit_price": "2.60",
        "currency": "USD",
        "quantity": 300000,
        "incoterm": "FOB",
        "lead_time_days": 45,
        "payment_terms_days": 45,
    }
    return Offer.model_validate(offer | changes)


# January 14 plus 105 days, and 32 more in transit, is May 31, the last day to deliver
@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"unit_price": "2.95"},
        {"unit_price": "1.90"},
        {"payment_terms_days": 30},
        {"payment_terms_days": 60},
        {"lead_time_days": 105},
        *({"incoterm": term} for term in ("FCA", "CIF", "DAP")),
    ],
)
def test_an_offer_at_the_edge_of_a_rule_is_allowed(changes: dict[str, Any]) -> None:
    assert counteroffer_refusals(_offer(**changes), 5, BOUNDS) == []


BREAKS_A_TERM = [
    ({"unit_price": "2.96"}, "POL-4.2"),
    ({"currency": "EUR"}, "POL-5.2"),
    ({"quantity": 299999}, "POL-4.4"),
    ({"payment_terms_days": 29}, "POL-5.1"),
    ({"payment_terms_days": 61}, "POL-5.1"),
    ({"incoterm": "EXW"}, "POL-5.3"),
    ({"lead_time_days": 106}, "POL-3.2"),
    ({"lead_time_days": 0}, "POL-3.2"),
    ({"lead_time_days": 2**31 - 1}, "POL-3.2"),
]


@pytest.mark.parametrize(("changes", "section"), BREAKS_A_TERM)
def test_neither_side_s_offer_may_break_a_term(changes: dict[str, Any], section: str) -> None:
    offer = _offer(**changes)
    assert [r.section for r in counteroffer_refusals(offer, 1, BOUNDS)] == [section]
    assert [r.section for r in final_offer_refusals(offer, BOUNDS)] == [section]


def test_only_our_own_offer_has_a_floor_and_a_last_round() -> None:
    for price in ("1.89", "0", "-1"):
        low = _offer(unit_price=price)
        assert [r.section for r in counteroffer_refusals(low, 5, BOUNDS)] == ["POL-4.2"]
    assert [r.section for r in counteroffer_refusals(_offer(), 6, BOUNDS)] == ["POL-4.1"]
    assert final_offer_refusals(_offer(unit_price="1.89"), BOUNDS) == []


def test_every_broken_rule_is_named_at_once() -> None:
    offer = _offer(unit_price="3.50", payment_terms_days=15)
    assert " ".join(map(str, counteroffer_refusals(offer, 1, BOUNDS))) == (
        "The unit price is above the walk-away price of 2.95 on these terms (POL-4.2). "
        "Payment must be net 30 to net 60 days (POL-5.1)."
    )


@pytest.mark.parametrize(
    ("days", "price"),
    [(-9999, "2.49"), (15, "2.49"), (30, "2.49"), (60, "2.50"), (2**31 - 1, "2.50")],
)
def test_payment_days_outside_the_policy_earn_nothing_more(days: int, price: str) -> None:
    """Without duty, 2.475 in total buys 2.475 / 0.993425 at net 30, and / 0.986849 at net 60."""
    costs = Costs(Decimal(1), Decimal(1), duty_rate_pct=Decimal(0), defect_rate_pct=Decimal(0))
    offer = _offer(incoterm="DAP", payment_terms_days=days)
    assert price_within(Decimal("2.475"), offer, costs) == Decimal(price)
