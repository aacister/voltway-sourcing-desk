"""Tests of total cost of ownership, on examples worked out by hand in docs/PLAN_PIPELINE.md."""

from dataclasses import replace
from decimal import Decimal

import pytest

from backend.tco import (
    CostBreakdown,
    Costs,
    cost_per_unit,
    highest_unit_price,
    tipping_points,
    total_cost,
)
from backend.thread_records import Offer

KESTREL = Costs(
    chargeable_weight_kg=Decimal("0.075"),
    freight_usd_per_kg=Decimal("0.380"),
    duty_rate_pct=Decimal("28.40"),
    defect_rate_pct=Decimal("0.40"),
)
MIZUHO = Costs(
    chargeable_weight_kg=Decimal("0.075"),
    freight_usd_per_kg=Decimal("0.420"),
    duty_rate_pct=Decimal("3.40"),
    defect_rate_pct=Decimal("0.08"),
)


def _offer(unit_price: str, incoterm: str, quantity: int = 300000, days: int = 45) -> Offer:
    """Return an offer in US dollars."""
    return Offer(
        unit_price=Decimal(unit_price),
        currency="USD",
        quantity=quantity,
        incoterm=incoterm,
        lead_time_days=45,
        payment_terms_days=days,
    )


def _breakdown(*amounts: str) -> CostBreakdown:
    """Return a breakdown from its amounts, in order."""
    return CostBreakdown(*map(Decimal, amounts))


def test_the_worked_examples_match_to_the_cent() -> None:
    assert total_cost(_offer("2.62", "FOB"), KESTREL) == _breakdown(
        "786000.00", "8550.00", "223224.00", "6288.00", "7752.33", "1016309.67", "3.3877"
    )
    assert total_cost(_offer("2.95", "CIF"), MIZUHO) == _breakdown(
        "885000.00", "0.00", "30090.00", "1416.00", "8728.77", "907777.23", "3.0259"
    )


@pytest.mark.parametrize(
    ("incoterm", "freight"),
    [("FCA", "8550.00"), ("FOB", "8550.00"), ("CIF", "0.00"), ("DAP", "0.00")],
)
def test_we_pay_freight_under_two_terms_and_duty_under_all(incoterm: str, freight: str) -> None:
    cost = total_cost(_offer("2.62", incoterm), KESTREL)
    assert cost.freight == Decimal(freight)
    assert cost.duty == Decimal("223224.00")


def test_goods_from_the_us_pay_no_duty() -> None:
    """5,000 cartons at $8.23, delivered, with a 0.50% defect rate."""
    domestic = Costs(Decimal("2.2"), Decimal("0.171"), Decimal("0.00"), Decimal("0.50"))
    assert total_cost(_offer("8.23", "DAP", quantity=5000), domestic) == _breakdown(
        "41150.00", "0.00", "0.00", "411.50", "405.86", "41155.64", "8.2311"
    )


def test_paying_later_and_fewer_defects_cost_less() -> None:
    offer = _offer("2.62", "FOB")
    later = total_cost(_offer("2.62", "FOB", days=60), KESTREL)
    better = total_cost(offer, replace(KESTREL, defect_rate_pct=Decimal("0.10")))
    assert later.total < total_cost(offer, KESTREL).total
    assert better.quality_risk == Decimal("1572.00")


@pytest.mark.parametrize(
    ("costs", "incoterm", "days", "highest"),
    [
        (KESTREL, "FOB", 45, "2.56"),  # (3.32 - 0.0285) / 1.282137 = 2.5672
        (KESTREL, "FOB", 60, "2.57"),  # Paying later leaves room for a higher price
        (KESTREL, "DAP", 45, "2.58"),  # So does a supplier that pays the freight
        (MIZUHO, "CIF", 45, "3.23"),  # 3.32 / 1.025737 = 3.2367
    ],
)
def test_a_limit_on_total_cost_allows_each_supplier_its_own_price(
    costs: Costs, incoterm: str, days: int, highest: str
) -> None:
    limit = Decimal("3.32")
    price = highest_unit_price(limit, incoterm, days, costs)
    assert price == Decimal(highest)
    at_limit = total_cost(_offer(highest, incoterm, days=days), costs)
    a_cent_more = total_cost(_offer(str(price + Decimal("0.01")), incoterm, days=days), costs)
    assert at_limit.per_unit <= limit < a_cent_more.per_unit


def test_the_cost_of_a_unit_agrees_with_the_whole_order_s() -> None:
    assert round(cost_per_unit(Decimal("2.62"), "FOB", 45, KESTREL), 4) == Decimal("3.3877")


@pytest.mark.parametrize("rate", ["defect_rate_pct", "duty_rate_pct", "freight_usd_per_kg"])
def test_the_order_changes_at_each_tipping_point(rate: str) -> None:
    """Worked out again in full, just below and just above the rate."""
    first, second = (_offer("2.62", "FOB"), KESTREL), (_offer("3.35", "CIF", days=30), MIZUHO)
    other = total_cost(*second).total
    assert total_cost(*first).total < other
    tipping = getattr(tipping_points(first, second), rate)
    step = Decimal("0.01")
    below = replace(KESTREL, **{rate: tipping - step})
    above = replace(KESTREL, **{rate: tipping + step})
    assert total_cost(first[0], below).total < other < total_cost(first[0], above).total


def test_freight_that_is_not_ours_to_pay_changes_nothing() -> None:
    first, second = (_offer("2.95", "CIF"), MIZUHO), (_offer("2.62", "FOB"), KESTREL)
    assert tipping_points(first, second).freight_usd_per_kg is None


def test_tipping_points_match_an_example_worked_out_by_hand() -> None:
    """Kestrel costs 3.387699 a unit and Mizuho 3.447233, so 0.059534 more: 2.2723% of 2.62."""
    first, second = (_offer("2.62", "FOB"), KESTREL), (_offer("3.35", "CIF", days=30), MIZUHO)
    points = tipping_points(first, second)
    assert points.defect_rate_pct == Decimal("1.54")  # 0.40, and half of 2.2723
    assert points.duty_rate_pct == Decimal("30.67")  # 28.40, and 2.2723
    assert points.freight_usd_per_kg == Decimal("1.17")  # 0.38, and 0.059534 / 0.075 kg
