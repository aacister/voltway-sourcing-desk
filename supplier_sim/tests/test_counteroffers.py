"""Tests of how suppliers come down in price, and of their answers to counteroffers."""

import json
from decimal import Decimal
from typing import Any

import pytest

from supplier_sim.concession import asking_price
from supplier_sim.conversation import DeliverMessage, Reply
from supplier_sim.personas import FILE, persona
from supplier_sim.scripted import reply_to

ROUNDS = range(1, 7)
SUPPLIERS = [record["supplier_id"] for record in json.loads(FILE.read_text(encoding="utf-8"))]


@pytest.mark.parametrize("supplier_id", SUPPLIERS)
def test_prices_never_rise_nor_go_below_the_lowest(supplier_id: str) -> None:
    supplier = persona(supplier_id)
    for product, lowest in supplier.reservation_prices_usd.items():
        prices = [asking_price(supplier, product, r) for r in ROUNDS]
        assert prices == sorted(prices, reverse=True)
        assert prices[0] > prices[-1] >= lowest


def _answer(supplier_id: str = "kestrel-cells", number: int = 3, **offer: Any) -> Reply:
    """Return a supplier's answer to a counteroffer, by default from Kestrel Cells in round 3."""
    ours = {
        "unit_price": "2.50",
        "currency": "USD",
        "quantity": 300000,
        "incoterm": "DAP",
        "lead_time_days": 20,
        "payment_terms_days": 45,
    }
    return reply_to(
        DeliverMessage.model_validate(
            {
                "operation": "deliver_message",
                "thread_id": 7,
                "round": number,
                "sent_at": "2027-01-14T09:00:00Z",
                "supplier_id": supplier_id,
                "text": "Our counteroffer.",
                "rfq": {"product": "cell-21700", "quantity": 300000},
                "offer": ours | offer,
            }
        )
    )


@pytest.mark.parametrize(
    ("ours", "theirs", "says"),
    [("2.70", "2.71", "can't meet"), ("2.71", "2.71", "agree"), ("2.80", "2.80", "agree")],
)
def test_a_supplier_agrees_to_a_price_as_good_as_its_next(
    ours: str, theirs: str, says: str
) -> None:
    reply = _answer(unit_price=ours)
    assert reply.round == 3
    assert reply.offer.unit_price == Decimal(theirs)
    assert says in reply.text
    assert f"at {theirs} USD each" in reply.text


@pytest.mark.parametrize(
    ("supplier_id", "asked", "agreed"),
    [("kestrel-cells", 45, 45), ("kestrel-cells", 60, 45), ("redwater-power", 45, 30)],
)
def test_a_supplier_waits_up_to_15_days_longer_for_its_money(
    supplier_id: str, asked: int, agreed: int
) -> None:
    assert _answer(supplier_id, payment_terms_days=asked).offer.payment_terms_days == agreed


def test_a_supplier_keeps_its_own_lead_time_and_delivery_terms() -> None:
    offer = _answer().offer
    assert (offer.lead_time_days, offer.incoterm, offer.quantity) == (45, "FOB", 300000)


@pytest.mark.parametrize("supplier_id", ["kestrel-cells", "hanbit-energy", "redwater-power"])
def test_no_answer_goes_below_the_price_the_round_asks(supplier_id: str) -> None:
    supplier = persona(supplier_id)
    for number in ROUNDS[1:]:
        answered = _answer(supplier_id, number, unit_price="0.01").offer.unit_price
        assert answered == asking_price(supplier, "cell-21700", number)
        assert answered >= supplier.reservation_prices_usd["cell-21700"]
