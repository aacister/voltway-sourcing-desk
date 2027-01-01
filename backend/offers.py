"""The rules on every offer a negotiator makes or takes, whatever the agents do."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from backend.refusal import Refusal
from backend.tco import Costs, highest_unit_price
from backend.thread_records import Offer

LAST_ROUND = 6
MIN_PAYMENT_DAYS = 30
PREFERRED_PAYMENT_DAYS = 45
MAX_PAYMENT_DAYS = 60
INCOTERMS = ("FCA", "FOB", "CIF", "DAP")

ROUNDS = "POL-4.1"
PRICE_LIMITS = "POL-4.2"
PROMISES = "POL-4.4"
PAYMENT_TERMS = "POL-5.1"
CURRENCY = "POL-5.2"
DELIVERY_TERMS = "POL-5.3"
DELIVERY_DATE = "POL-3.2"


@dataclass(frozen=True)
class Bounds:
    """What an event allows one supplier's offer, on the event's own date."""

    walk_away_unit_price: Decimal  # On the offer's terms
    floor_unit_price: Decimal
    currency: str
    quantity: int
    today: date
    delivery_by: date
    transit_days: int  # From the supplier's country


def price_within(cost_limit: Decimal, offer: Offer, costs: Costs) -> Decimal:
    """Return the highest price on an offer's terms that keeps a unit's total cost within a limit.

    Payment days that the policy doesn't allow count as the nearest that it does.
    """
    days = min(max(offer.payment_terms_days, MIN_PAYMENT_DAYS), MAX_PAYMENT_DAYS)
    return highest_unit_price(cost_limit, offer.incoterm, days, costs)


def longest_lead_time(today: date, delivery_by: date, transit_days: int) -> int:
    """Return the most days a supplier may take before the goods set off, to arrive in time."""
    return (delivery_by - today).days - transit_days


def counteroffer_refusals(offer: Offer, answered_round: int, bounds: Bounds) -> list[Refusal]:
    """Return every reason an offer of ours may not be sent."""
    checks = [
        (answered_round >= LAST_ROUND, ROUNDS, f"There are no more than {LAST_ROUND} rounds"),
        (
            offer.unit_price < bounds.floor_unit_price,
            PRICE_LIMITS,
            f"The unit price is below the floor of {bounds.floor_unit_price}",
        ),
    ]
    return [*_failed(checks), *_term_refusals(offer, bounds)]


def final_offer_refusals(offer: Offer, bounds: Bounds) -> list[Refusal]:
    """Return every reason a supplier's offer may not be taken as its final one."""
    return _term_refusals(offer, bounds)


def _term_refusals(offer: Offer, bounds: Bounds) -> list[Refusal]:
    """Return what is wrong with an offer's price and terms, whoever made it."""
    longest = longest_lead_time(bounds.today, bounds.delivery_by, bounds.transit_days)
    return _failed(
        [
            (
                offer.unit_price > bounds.walk_away_unit_price,
                PRICE_LIMITS,
                f"The unit price is above the walk-away price of {bounds.walk_away_unit_price} "
                "on these terms",
            ),
            (
                offer.currency != bounds.currency,
                CURRENCY,
                f"The offer must be in {bounds.currency}",
            ),
            (
                offer.quantity != bounds.quantity,
                PROMISES,
                f"The quantity must be the RFQ's {bounds.quantity:,}",
            ),
            (
                not MIN_PAYMENT_DAYS <= offer.payment_terms_days <= MAX_PAYMENT_DAYS,
                PAYMENT_TERMS,
                f"Payment must be net {MIN_PAYMENT_DAYS} to net {MAX_PAYMENT_DAYS} days",
            ),
            (
                offer.incoterm not in INCOTERMS,
                DELIVERY_TERMS,
                f"Delivery terms must be one of {', '.join(INCOTERMS)}",
            ),
            (
                not 1 <= offer.lead_time_days <= longest,
                DELIVERY_DATE,
                f"The lead time must be 1 to {longest} days, to deliver by {bounds.delivery_by} "
                f"after {bounds.transit_days} days in transit",
            ),
        ]
    )


def _failed(checks: list[tuple[bool, str, str]]) -> list[Refusal]:
    """Return the refusals of the checks that failed."""
    return [Refusal(section, reason) for failed, section, reason in checks if failed]
