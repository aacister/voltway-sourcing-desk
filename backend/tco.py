"""Total cost of ownership (POL-6.1), as pure functions. All of it in US dollars."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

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


def _cents(amount: Decimal) -> Decimal:
    """Round an amount to the cent."""
    return amount.quantize(CENT, ROUND_HALF_UP)
