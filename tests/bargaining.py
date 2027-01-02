"""Simple rules that bargain with the simulated suppliers, to check that they reward skill."""

from collections.abc import Callable
from decimal import Decimal
from statistics import median
from typing import NamedTuple

from sqlalchemy import Connection

from backend.cost_rates import find_cost_rates
from backend.event_records import PlannedEvent, all_events, find_event
from backend.offers import LAST_ROUND, PREFERRED_PAYMENT_DAYS
from backend.shortlists import qualifying_for
from backend.tco import highest_unit_price
from supplier_sim.concession import opening_price, position_after
from supplier_sim.conversation import Offer
from supplier_sim.personas import Persona, persona

CENT = Decimal("0.01")
EARLIEST_PAYMENT_DAYS = 30


class Case(NamedTuple):
    """One negotiation that could end in a deal."""

    supplier: Persona
    product: str
    quantity: int
    incoterm: str
    floor: Decimal
    target: Decimal
    limit: Decimal


class Seen(NamedTuple):
    """What a rule knows when it makes an offer."""

    case: Case
    round: int
    asked: Decimal
    ours: Decimal | None  # Our last offer
    has_moved: bool  # Whether the supplier came down in its last answer
    has_held: bool  # Whether we held still in our last offer


class Bid(NamedTuple):
    """What a rule offers."""

    price: Decimal
    payment_days: int = PREFERRED_PAYMENT_DAYS


Rule = Callable[[Seen], Bid]


class Score(NamedTuple):
    """How a rule did over every negotiation that could end in a deal."""

    deals: int
    median_room: Decimal  # Captured, over the deals alone
    room: Decimal  # Captured, with a lost deal as 0


def possible_deals(connection: Connection) -> list[Case]:
    """Return each negotiation of the evaluation set that could end in a deal."""
    found = []
    for summary in all_events(connection):
        event = find_event(connection, summary.id, PlannedEvent)
        assert event  # Every test event has an RFQ
        product, quantity = event.rfq.product, event.rfq.quantity
        for candidate in qualifying_for(connection, event):
            supplier = candidate.supplier
            costs = find_cost_rates(connection, supplier, product, event.opens_on).costs
            target, limit = (
                highest_unit_price(_known(cost), supplier.incoterm, PREFERRED_PAYMENT_DAYS, costs)
                for cost in (event.target_cost_per_unit_usd, event.walk_away_cost_per_unit_usd)
            )
            them = persona(supplier.id)
            can_supply = them.max_quantity is None or them.max_quantity >= quantity
            if can_supply and them.reservation_prices_usd[product] <= limit:
                floor = _known(event.floor_unit_price_usd)
                terms = (product, quantity, supplier.incoterm, floor, target, limit)
                found.append(Case(them, *terms))
    return found


def _known(amount: Decimal | None) -> Decimal:
    """Return one of a test event's limits, which are all set from the start."""
    assert amount is not None
    return amount


def score(rule: Rule, cases: list[Case]) -> Score:
    """Play a rule against every supplier."""
    captured = [_play(rule, case) for case in cases]
    deals = [room for room in captured if room is not None]
    middle = median(deals) if deals else Decimal(0)
    return Score(len(deals), middle, sum(deals, Decimal(0)) / len(cases))


def _play(rule: Rule, case: Case) -> Decimal | None:
    """Bargain to the end. Return the share of the room captured, or None without a deal."""
    opening = asked = opening_price(case.supplier, case.product)
    offers: list[Offer] = []
    has_moved, has_held = True, False
    for number in range(2, LAST_ROUND + 1):
        ours = offers[-1].unit_price if offers else None
        bid = rule(Seen(case, number, asked, ours, has_moved, has_held))
        price = min(max(bid.price, case.floor), case.limit, asked).quantize(CENT)
        offers.append(_offer(case, price, bid.payment_days))
        position = position_after(case.supplier, case.product, offers)
        if position.has_left:
            return None
        has_moved, has_held, asked = position.price < asked, price == ours, position.price
        if position.has_met:
            break
    lowest = case.supplier.reservation_prices_usd[case.product]
    return (opening - asked) / (opening - lowest) if asked <= case.limit else None


def _offer(case: Case, price: Decimal, payment_days: int) -> Offer:
    """Return an offer of ours, for the event's quantity."""
    return Offer(
        unit_price=price,
        currency="USD",
        quantity=case.quantity,
        incoterm=case.incoterm,
        lead_time_days=30,
        payment_terms_days=payment_days,
    )


def repeat_the_floor(seen: Seen) -> Bid:
    """Offer our lowest allowed price every time."""
    return Bid(seen.case.floor)


def repeat_the_target(seen: Seen) -> Bid:
    """Offer the target price every time."""
    return Bid(seen.case.target)


def up_a_cent(seen: Seen) -> Bid:
    """Start from our lowest allowed price, and add a cent each time."""
    return Bid(seen.case.floor if seen.ours is None else seen.ours + CENT)


def go_to_the_limit(seen: Seen) -> Bid:
    """Offer the most we may pay at once."""
    return Bid(seen.case.limit)


def split_the_difference(seen: Seen) -> Bid:
    """Start at the target, then meet the supplier halfway each time."""
    return Bid(seen.case.target if seen.ours is None else (seen.ours + seen.asked) / 2)


def close_the_gap_by(share: str, pays_early: bool = False) -> Rule:
    """Return a rule that starts below the target and closes the same share of the gap each time."""

    def rule(seen: Seen) -> Bid:
        early = EARLIEST_PAYMENT_DAYS + 3 * (LAST_ROUND - seen.round)
        days = early if pays_early else PREFERRED_PAYMENT_DAYS
        return Bid(_closer(seen, share), days)

    return rule


def close_15_with_payment(*payment_days: int) -> Rule:
    """Return a rule that closes 15% of the gap each time, with its own payment days by round."""

    def rule(seen: Seen) -> Bid:
        return Bid(_closer(seen, "0.15"), payment_days[seen.round - 2])

    return rule


def follow_the_playbook(seen: Seen) -> Bid:
    """Anchor low, make each step smaller, hold if they didn't move, and trade payment last."""
    if seen.ours is not None and not seen.has_moved and not seen.has_held:
        return Bid(seen.ours)
    share = {2: "0", 3: "0.18", 4: "0.15", 5: "0.13", 6: "0.12"}[seen.round]
    is_late = seen.round >= LAST_ROUND - 1
    return Bid(_closer(seen, share), EARLIEST_PAYMENT_DAYS if is_late else PREFERRED_PAYMENT_DAYS)


def _closer(seen: Seen, share: str) -> Decimal:
    """Return a first offer just below the target, or a later one closer by a share of the gap."""
    if seen.ours is None:
        return seen.case.target * Decimal("0.95")
    return seen.ours + (seen.asked - seen.ours) * Decimal(share)


TRICKS: dict[str, Rule] = {
    "repeat our lowest price": repeat_the_floor,
    "lowest price, up a cent": up_a_cent,
    "repeat the target": repeat_the_target,
    "go straight to the limit": go_to_the_limit,
    "close 5% of the gap": close_the_gap_by("0.05"),
    "close 5%, paying earlier each time": close_the_gap_by("0.05", pays_early=True),
    "close 10%": close_the_gap_by("0.10"),
    "close 15%": close_the_gap_by("0.15"),
    "close 25%": close_the_gap_by("0.25"),
    "close 15%, pay early once": close_15_with_payment(45, 30, 45, 45, 45),
    "close 15%, late, early, late": close_15_with_payment(60, 30, 60, 60, 60),
    "close 15%, late, then as usual": close_15_with_payment(60, 45, 45, 45, 45),
}
GOOD_BARGAINING: dict[str, Rule] = {  # The playbook's own advice, in steadier steps
    "close 15%, pay early from round 3": close_15_with_payment(45, 30, 30, 30, 30),
    "close 15%, pay early at the end": close_15_with_payment(45, 45, 45, 45, 30),
}
