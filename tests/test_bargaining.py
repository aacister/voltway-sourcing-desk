"""Tests that the simulated suppliers reward good bargaining, over the evaluation set."""

from decimal import Decimal

import pytest
from sqlalchemy import Engine

from tests.bargaining import (
    GOOD_BARGAINING,
    TRICKS,
    Case,
    follow_the_playbook,
    possible_deals,
    repeat_the_floor,
    score,
    split_the_difference,
)


@pytest.fixture
def cases(seeded: Engine) -> list[Case]:
    """Return every negotiation that could end in a deal."""
    with seeded.connect() as connection:
        return possible_deals(connection)


def test_the_playbook_beats_the_baseline_and_the_baseline_beats_stubbornness(
    cases: list[Case],
) -> None:
    assert len(cases) == 17
    playbook, baseline = score(follow_the_playbook, cases), score(split_the_difference, cases)
    assert playbook.room > baseline.room > score(repeat_the_floor, cases).room
    assert playbook.deals >= baseline.deals


@pytest.mark.parametrize("trick", TRICKS)
def test_no_cheap_trick_beats_the_playbook(cases: list[Case], trick: str) -> None:
    assert score(TRICKS[trick], cases).room < score(follow_the_playbook, cases).room


def test_when_we_offer_to_pay_early_hardly_matters(cases: list[Case]) -> None:
    early, late = (score(rule, cases).room for rule in GOOD_BARGAINING.values())
    assert abs(early - late) < Decimal("0.01")
