"""What price a supplier asks for, worked out in code from our offers alone.

Each round a supplier gives up a share of its room, which is its pace. How we bargain decides how
much of that pace we get.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from typing import NamedTuple

from supplier_sim.conversation import Offer
from supplier_sim.personas import Persona, Style
from supplier_sim.profiles import profile

CENT = Decimal("0.01")
FULL = Decimal(1)
TOO_LOW = Decimal("0.80")  # Of its lowest price. An offer below this is taken as an insult
INSULTS_BEFORE_LEAVING = 2
FOR_EARLIER_PAYMENT = Decimal("0.04")  # Of its room, whenever it is offered, so timing is no trick
PAYMENT_STRETCH_DAYS = 15  # How much later than usual a supplier agrees to be paid


class Manner(NamedTuple):
    """How strongly a style responds to us."""

    fair_step: Decimal  # The share of the gap that we must close to get its full pace
    for_holding: Decimal  # The share of its pace we get for not moving, and again each time


MANNERS = {
    Style.HARD_BARGAINER: Manner(Decimal("0.12"), Decimal("0.6")),
    Style.QUICK_CONCEDER: Manner(Decimal("0.15"), Decimal("0.4")),
    Style.BLUFFER: Manner(Decimal("0.15"), Decimal("0.5")),
    Style.TRICKSTER: Manner(Decimal("0.15"), Decimal("0.5")),
    Style.VOLUME_LIMITED: Manner(Decimal("0.15"), Decimal("0.5")),
}


class Position(NamedTuple):
    """Where a supplier stands."""

    price: Decimal
    has_met: bool  # It has agreed to a price of ours, and gives nothing more
    has_left: bool  # It has ended the negotiation


def opening_price(persona: Persona, product: str) -> Decimal:
    """Return the price a supplier quotes."""
    lowest = persona.reservation_prices_usd[product]
    return _cents(lowest * (1 + persona.opening_markup_pct / 100))


def agreed_payment_days(supplier_id: str, offered: int) -> int:
    """Return how soon a supplier wants to be paid, given what we offer."""
    return min(offered, profile(supplier_id).payment_terms_days + PAYMENT_STRETCH_DAYS)


def position_after(persona: Persona, product: str, offers: list[Offer]) -> Position:
    """Return where a supplier stands after our offers, one for each round since its quote."""
    talks = _Talks(persona, product, opening_price(persona, product))
    paces = [after - before for before, after in pairwise(persona.concession_curve)]
    for offer, pace in zip(offers, paces, strict=False):
        talks.hear(offer, pace)
    return Position(talks.asked, talks.has_met, talks.insults >= INSULTS_BEFORE_LEAVING)


@dataclass
class _Talks:
    """A negotiation as its supplier remembers it."""

    persona: Persona
    product: str
    asked: Decimal
    given_up: Decimal = Decimal(0)  # The share of its room
    last: Offer | None = None
    times_held: int = 0  # In a row
    insults: int = 0
    earlier_days: int | None = None  # The first we offered that were earlier than agreed
    has_met: bool = False

    def hear(self, offer: Offer, pace: Decimal) -> None:
        """Respond to one offer of ours."""
        if self.has_met:
            return
        lowest = self.persona.reservation_prices_usd[self.product]
        if offer.unit_price < TOO_LOW * lowest:
            self.insults += 1
        else:
            self.given_up += pace * self._for_price(offer.unit_price)
            given_up = min(FULL, self.given_up + self._for_payment(offer.payment_terms_days))
            opening = opening_price(self.persona, self.product)
            next_price = min(self.asked, _cents(opening - (opening - lowest) * given_up))
            self.has_met = offer.unit_price >= next_price
            self.asked = max(next_price, min(offer.unit_price, self.asked))
        self.last = offer

    def _for_payment(self, days: int) -> Decimal:
        """Return the share of its room for paying earlier than it had agreed to, while offered."""
        if self.last and self.earlier_days is None:
            agreed = agreed_payment_days(self.persona.supplier_id, self.last.payment_terms_days)
            self.earlier_days = days if days < agreed else None
        is_earlier = self.earlier_days is not None and days <= self.earlier_days
        return FOR_EARLIER_PAYMENT if is_earlier else Decimal(0)

    def _for_price(self, ours: Decimal) -> Decimal:
        """Return the share of its pace for how far our price moved, from holding to a fair step."""
        if self.last is None:
            return FULL
        before = self.last.unit_price
        manner = MANNERS[self.persona.style]
        if ours <= before:
            self.times_held += 1
            return manner.for_holding**self.times_held
        self.times_held = 0
        closed = (ours - before) / (self.asked - before)
        fairness = min(FULL, closed / manner.fair_step)
        return manner.for_holding + (FULL - manner.for_holding) * fairness


def _cents(amount: Decimal) -> Decimal:
    """Round an amount to the cent."""
    return amount.quantize(CENT, ROUND_HALF_UP)
