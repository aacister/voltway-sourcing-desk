"""Every rate that a supplier's total cost depends on, as it stands on a date."""

from datetime import date
from typing import NamedTuple

from sqlalchemy import Connection

from backend.market_rates import DutyRate, FreightRate, find_duty_rate, find_freight_rate
from backend.products import find_product
from backend.supplier_records import Supplier
from backend.tco import Costs


class CostRates(NamedTuple):
    """What a product from a supplier costs beyond its price, and the rates it comes from."""

    costs: Costs
    freight: FreightRate
    duty: DutyRate


def find_cost_rates(
    connection: Connection, supplier: Supplier, product_code: str, on: date
) -> CostRates:
    """Return the latest rates for a product from a supplier."""
    product = find_product(connection, product_code)
    assert product  # Orders and RFQs are only for products in the spec library
    freight = find_freight_rate(connection, supplier.country, on)
    duty = find_duty_rate(connection, supplier.category, supplier.country, on)
    costs = Costs(
        chargeable_weight_kg=product.chargeable_weight_kg,
        freight_usd_per_kg=freight.usd_per_kg,
        duty_rate_pct=duty.duty_rate_pct,
        defect_rate_pct=supplier.defect_rate_pct,
    )
    return CostRates(costs, freight, duty)
