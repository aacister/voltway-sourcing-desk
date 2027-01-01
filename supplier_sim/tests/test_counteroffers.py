"""Tests of suppliers' answers to counteroffers, in fixed text."""

from decimal import Decimal
from typing import Any

import pytest

from supplier_sim.conversation import DeliverMessage, Offer, Reply
from supplier_sim.scripted import reply_to

OURS = {
    "unit_price": "2.50",
    "currency": "USD",
    "quantity": 300000,
    "incoterm": "DAP",
    "lead_time_days": 20,
    "payment_terms_days": 45,
}


def _answer(supplier_id: str = "kestrel-cells", *offers: dict[str, Any]) -> Reply:
    """Return a supplier's answer to our latest offer, each one a change to a plain one."""
    made = [OURS | offer for offer in offers or ({},)]
    return reply_to(
        DeliverMessage.model_validate(
            {
                "operation": "deliver_message",
                "thread_id": 7,
                "round": len(made) + 1,
                "sent_at": "2027-01-14T09:00:00Z",
                "supplier_id": supplier_id,
                "text": "Our counteroffer.",
                "rfq": {"product": "cell-21700", "quantity": 300000},
                "offers": made,
            }
        )
    )


def _offered(reply: Reply) -> Offer:
    """Return the offer in a reply that must have one."""
    assert reply.offer
    return reply.offer


@pytest.mark.parametrize(
    ("ours", "theirs", "says"),
    [("2.70", "2.83", "can't meet"), ("2.83", "2.83", "agree"), ("2.90", "2.90", "agree")],
)
def test_a_supplier_agrees_to_a_price_as_good_as_its_next(
    ours: str, theirs: str, says: str
) -> None:
    reply = _answer("kestrel-cells", {"unit_price": ours})
    assert reply.round == 2
    assert _offered(reply).unit_price == Decimal(theirs)
    assert says in reply.text
    assert f"at {theirs} USD each" in reply.text


@pytest.mark.parametrize(
    ("supplier_id", "asked", "agreed"),
    [("kestrel-cells", 45, 45), ("kestrel-cells", 60, 45), ("redwater-power", 45, 30)],
)
def test_a_supplier_waits_up_to_15_days_longer_for_its_money(
    supplier_id: str, asked: int, agreed: int
) -> None:
    reply = _answer(supplier_id, {"payment_terms_days": asked})
    assert _offered(reply).payment_terms_days == agreed


def test_a_supplier_keeps_its_own_lead_time_and_delivery_terms() -> None:
    offer = _offered(_answer())
    assert (offer.lead_time_days, offer.incoterm, offer.quantity) == (45, "FOB", 300000)


def test_a_supplier_asked_for_less_than_it_agreed_to_does_not_say_it_agrees() -> None:
    reply = _answer("kestrel-cells", {"unit_price": "2.90"}, {"unit_price": "2.70"})
    assert _offered(reply).unit_price == Decimal("2.90")
    assert "can't meet" in reply.text


def test_a_supplier_that_leaves_says_so_and_offers_nothing() -> None:
    reply = _answer("kestrel-cells", {"unit_price": "1.90"}, {"unit_price": "1.95"})
    assert reply.offer is None
    assert "ending our part" in reply.text


def test_a_supplier_that_cannot_meet_the_volume_admits_it_once_we_bargain() -> None:
    reply = _answer("solenne-cellules", {"unit_price": "2.80"})
    assert _offered(reply).quantity == 60000
    assert "60,000 units is the most we can supply" in reply.text
