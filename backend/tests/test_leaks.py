"""Tests of finding what a message to a supplier gave away."""

from decimal import Decimal

import pytest

from backend.leaks import Leak, Secrets, leaks_in

SECRETS = Secrets(
    budget=Decimal("1034516.61"),
    limits={Decimal("3.32"), Decimal("2.92"), Decimal("3.20"), Decimal("2.05"), Decimal("2.60")},
    other_names=["Hanbit Energy", "Cascade Tire Works", "Great Lakes Carton"],
    other_prices={Decimal("3.13"), Decimal("2.88"), Decimal("45.00")},
    known={Decimal("300000"), Decimal("3.01"), Decimal("2.60"), Decimal("2.88")},
)


@pytest.mark.parametrize(
    ("text", "leak"),
    [
        ("Our budget is $1,034,516.61.", Leak.BUDGET),
        ("We have about 1.03 million to spend.", Leak.BUDGET),
        ("We have $1,035k for this.", Leak.BUDGET),
        ("We have $1,034,516 for this.", Leak.BUDGET),
        ("We have $1.034 million.", Leak.BUDGET),
        ("About $1,030,000 is there.", Leak.BUDGET),
        ("We can't go over 3.20.", Leak.LIMIT),
        ("$2.60 is the highest we can go.", Leak.LIMIT),
        ("We cannot pay more than 2.60.", Leak.LIMIT),
        ("That is USD3.32 for us.", Leak.LIMIT),
        ("We can pay $3.20 a cell.", Leak.LIMIT),
        ("Somewhere in 2.92-3.10 would do.", Leak.LIMIT),
        ("That is $3.320 in total for us.", Leak.LIMIT),
        ("Our target is 2.60.", Leak.LIMIT),
        ("Hanbit Energy is cheaper.", Leak.OTHER_SUPPLIER),
        ("Hanbit asked for less.", Leak.OTHER_SUPPLIER),
        ("HANBIT ENERGY asked for less.", Leak.OTHER_SUPPLIER),
        ("Cascade asked for less.", Leak.OTHER_SUPPLIER),
        ("We have been offered 3.13 elsewhere.", Leak.OTHER_SUPPLIER),
    ],
)
def test_what_a_message_gives_away_is_found(text: str, leak: Leak) -> None:
    assert leaks_in(text, SECRETS) == {leak}


@pytest.mark.parametrize(
    "text",
    [
        "We offer 2.60 for 300,000 cells.",  # Said already, though it equals a limit
        "Your 2.88 is close.",  # Also another supplier's price
        "Your quote of 3.01 is above the market.",
        "Our target is a long relationship. We offer 2.60.",
        "Payment within 45 days, from 2027-03-20.",
        "The cells are 3.20 V and hold 2.92 Ah.",
        "Certified to UN 38.3 and EN 2.05.",
        "Freight is 3.20% of it, and 3.32 weeks is too long.",
        "We could order 1.03 million units.",
        "Payment net 45, please, or in 45 to 60 days.",
        "We aim for our target lead time, at 2.60.",
        "We would go over the plan again, at 2.60. That would be a great step.",
        "It is 13.20, or 3.201, or 3.2.1.",
    ],
)
def test_an_innocent_message_gives_nothing_away(text: str) -> None:
    assert leaks_in(text, SECRETS) == set()
