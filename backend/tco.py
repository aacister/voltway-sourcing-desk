"""Total cost of ownership (POL-6.1), as pure functions. All of it in US dollars."""

from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from backend.thread_records import Offer

CENT = Decimal("0.01")
PER_UNIT = Decimal("0.0001")
BUYER_PAYS_FREIGHT = ("FCA", "FOB")
CREDIT_A_YEAR = Decimal("0.08")
DAYS_A_YEAR = 365
UNITS_LOST_FOR_EACH_DEFECT = 2


@dataclass(frozen=True)
class Costs:
    """What the parts of the total depend on, apart from the offer itself."""

    chargeable_weight_kg: Decimal  # Of one unit
    freight_usd_per_kg: Decimal
    duty_rate_pct: Decimal
    defect_rate_pct: Decimal


@dataclass(frozen=True)
class CostBreakdown:
    """Each part of an offer's total cost, for the whole order. The credit is taken off."""

    price: Decimal
    freight: Decimal
    duty: Decimal
    quality_risk: Decimal
    payment_credit: Decimal
    total: Decimal
    per_unit: Decimal


def total_cost(offer: Offer, costs: Costs) -> CostBreakdown:
    """Return an offer's total cost. Each part is rounded to the cent, then added up."""
    price = offer.unit_price * offer.quantity
    weight = costs.chargeable_weight_kg * offer.quantity
    is_ours_to_ship = offer.incoterm in BUYER_PAYS_FREIGHT
    freight = _cents(weight * costs.freight_usd_per_kg if is_ours_to_ship else Decimal(0))
    duty = _cents(price * costs.duty_rate_pct / 100)
    quality_risk = _cents(price * costs.defect_rate_pct / 100 * UNITS_LOST_FOR_EACH_DEFECT)
    credit = _cents(price * CREDIT_A_YEAR * offer.payment_terms_days / DAYS_A_YEAR)
    total = _cents(price) + freight + duty + quality_risk - credit
    return CostBreakdown(
        price=_cents(price),
        freight=freight,
        duty=duty,
        quality_risk=quality_risk,
        payment_credit=credit,
        total=total,
        per_unit=(total / offer.quantity).quantize(PER_UNIT, ROUND_HALF_UP),
    )


def cost_per_unit(unit_price: Decimal, incoterm: str, payment_days: int, costs: Costs) -> Decimal:
    """Return what one unit costs in total, before any rounding."""
    return unit_price * _times_price(payment_days, costs) + _freight_per_unit(incoterm, costs)


def highest_unit_price(limit: Decimal, incoterm: str, payment_days: int, costs: Costs) -> Decimal:
    """Return the highest price, to the cent, that keeps a unit's total cost within a limit."""
    price = (limit - _freight_per_unit(incoterm, costs)) / _times_price(payment_days, costs)
    return price.quantize(CENT, ROUND_DOWN)


@dataclass(frozen=True)
class TippingPoints:
    """Each rate at which an offer, all else the same, would cost what another does."""

    defect_rate_pct: Decimal
    duty_rate_pct: Decimal
    freight_usd_per_kg: Decimal | None  # None when the freight isn't ours to pay


def tipping_points(first: tuple[Offer, Costs], second: tuple[Offer, Costs]) -> TippingPoints:
    """Return how far each rate behind the first offer could rise before the second costs less."""
    offer, costs = first
    gap = _offer_per_unit(*second) - _offer_per_unit(offer, costs)
    share = 100 * gap / offer.unit_price
    freight = costs.freight_usd_per_kg + gap / costs.chargeable_weight_kg
    return TippingPoints(
        defect_rate_pct=(costs.defect_rate_pct + share / UNITS_LOST_FOR_EACH_DEFECT).quantize(CENT),
        duty_rate_pct=(costs.duty_rate_pct + share).quantize(CENT),
        freight_usd_per_kg=(
            freight.quantize(CENT) if offer.incoterm in BUYER_PAYS_FREIGHT else None
        ),
    )


def _offer_per_unit(offer: Offer, costs: Costs) -> Decimal:
    """Return what one unit of an offer costs in total, before any rounding."""
    return cost_per_unit(offer.unit_price, offer.incoterm, offer.payment_terms_days, costs)


def _times_price(payment_days: int, costs: Costs) -> Decimal:
    """Return the price and every part that grows with it, as a multiple of the price."""
    extra_pct = costs.duty_rate_pct + costs.defect_rate_pct * UNITS_LOST_FOR_EACH_DEFECT
    return 1 + extra_pct / 100 - CREDIT_A_YEAR * payment_days / DAYS_A_YEAR


def _freight_per_unit(incoterm: str, costs: Costs) -> Decimal:
    """Return the freight on one unit, if it is ours to pay."""
    if incoterm not in BUYER_PAYS_FREIGHT:
        return Decimal(0)
    return costs.chargeable_weight_kg * costs.freight_usd_per_kg


def _cents(amount: Decimal) -> Decimal:
    """Round an amount to the cent."""
    return amount.quantize(CENT, ROUND_HALF_UP)
