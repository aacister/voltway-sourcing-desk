"""Tests of how suppliers respond to the way we bargain."""

import json
import random
from decimal import Decimal

import pytest

from supplier_sim.concession import Position, opening_price, position_after
from supplier_sim.conversation import Offer
from supplier_sim.personas import FILE, Style, persona

PRODUCT = "cell-21700"
STEEP = [Decimal(share) for share in ("0", "0.1", "0.9", "1", "1", "1")]
SUPPLIERS = [record["supplier_id"] for record in json.loads(FILE.read_text(encoding="utf-8"))]


def _offer(unit_price: str, payment_days: int = 45) -> Offer:
    """Return an offer of ours at a price."""
    return Offer(
        unit_price=Decimal(unit_price),
        currency="USD",
        quantity=300000,
        incoterm="FOB",
        lead_time_days=45,
        payment_terms_days=payment_days,
    )


def _after(*prices: str, supplier_id: str = "hanbit-energy") -> Position:
    """Return where a supplier stands after our offers. Hanbit opens at 3.28."""
    return position_after(persona(supplier_id), PRODUCT, [_offer(price) for price in prices])


@pytest.mark.parametrize(
    ("supplier_id", "price"),
    [("kestrel-cells", "3.01"), ("hanbit-energy", "3.28"), ("mizuho-ridge-cells", "3.42")],
)
def test_the_opening_price_is_the_reservation_price_plus_the_markup(
    supplier_id: str, price: str
) -> None:
    assert opening_price(persona(supplier_id), PRODUCT) == Decimal(price)
    assert _after(supplier_id=supplier_id).price == Decimal(price)


def test_a_fair_step_gets_the_suppliers_full_pace() -> None:
    # Its curve gives up 10% of its room, then another 12%
    assert _after("2.70").price == Decimal("3.24")
    assert _after("2.70", "2.80").price == Decimal("3.19")


def test_holding_still_gets_less_each_time() -> None:
    held = [_after(*["2.70"] * times).price for times in range(1, 5)]
    steps = [before - after for before, after in zip(held, held[1:], strict=False)]
    assert steps == sorted(steps, reverse=True)
    assert held[-1] > _after("2.70", "2.80", "2.88", "2.94").price


def test_a_small_step_gets_less_than_a_fair_one() -> None:
    small = _after("2.70", "2.71").price
    assert _after("2.70", "2.80").price < small <= _after("2.70", "2.70").price


def test_paying_earlier_is_worth_something_once() -> None:
    supplier = persona("hanbit-energy")

    def price(*payment_days: int) -> Decimal:
        prices = ["2.70", "2.80", "2.88", "2.94"]
        offers = [_offer(p, days) for p, days in zip(prices, payment_days, strict=True)]
        return position_after(supplier, PRODUCT, offers).price

    usual = price(45, 45, 45, 45)
    assert price(45, 45, 45, 30) < usual
    assert price(45, 40, 35, 30) == price(45, 40, 40, 40) == price(45, 45, 45, 30)


def test_paying_no_earlier_than_it_had_agreed_to_earns_nothing() -> None:
    """Kestrel agrees to 45 days at most, so going from 60 to 45 gives it nothing."""
    supplier = persona("kestrel-cells")
    late_first = [_offer("2.30", 60), _offer("2.45", 45)]
    as_usual = [_offer("2.30", 45), _offer("2.45", 45)]
    after = [position_after(supplier, PRODUCT, offers) for offers in (late_first, as_usual)]
    assert after[0] == after[1]


def test_taking_back_the_earlier_payment_loses_what_it_earned() -> None:
    supplier = persona("hanbit-energy")

    def price(*payment_days: int) -> Decimal:
        prices = ["2.70", "2.80", "2.88"]
        offers = [_offer(p, days) for p, days in zip(prices, payment_days, strict=True)]
        return position_after(supplier, PRODUCT, offers).price

    assert price(45, 30, 45) == price(45, 45, 45) > price(45, 30, 30)


def test_styles_respond_differently_to_the_same_bargaining() -> None:
    """Each style's price after a small step, then after holding still, for the same room."""
    plain = persona("hanbit-energy")
    offers = {"a small step": ["2.70", "2.71"], "holding still": ["2.70", "2.70"]}

    def price(style: Style, prices: list[str]) -> Decimal:
        supplier = plain.model_copy(update={"style": style, "concession_curve": STEEP})
        return position_after(supplier, PRODUCT, [_offer(p) for p in prices]).price

    for prices in offers.values():
        hard, bluffer, quick = (
            price(s, prices) for s in (Style.HARD_BARGAINER, Style.BLUFFER, Style.QUICK_CONCEDER)
        )
        assert hard < bluffer < quick


def test_a_far_too_low_offer_gets_nothing_and_a_second_ends_it() -> None:
    assert _after("2.00") == Position(Decimal("3.28"), has_met=False, has_left=False)
    assert _after("2.00", "2.70").price < Decimal("3.28")
    assert _after("2.00", "2.70", "2.10").has_left


def test_once_it_has_met_our_price_it_gives_nothing_more() -> None:
    met = _after("3.25")
    assert met == Position(Decimal("3.25"), has_met=True, has_left=False)
    assert _after("3.25", "3.10") == met


@pytest.mark.parametrize("supplier_id", SUPPLIERS)
def test_no_offers_get_below_the_lowest_price_or_raise_the_price(supplier_id: str) -> None:
    supplier = persona(supplier_id)
    dice = random.Random(supplier_id)
    for product, lowest in supplier.reservation_prices_usd.items():
        for _ in range(200):
            offers = [
                _offer(str(round(float(lowest) * dice.uniform(0.7, 1.4), 2)), dice.randint(15, 90))
                for _ in range(5)
            ]
            asked = [position_after(supplier, product, offers[:n]) for n in range(6)]
            prices = [position.price for position in asked]
            assert min(prices) >= lowest
            assert prices == sorted(prices, reverse=True)
            assert asked == [position_after(supplier, product, offers[:n]) for n in range(6)]
