"""What price a supplier asks for, computed in code."""

from decimal import ROUND_HALF_UP, Decimal

from supplier_sim.personas import Persona

CENT = Decimal("0.01")


def opening_price(persona: Persona, product: str) -> Decimal:
    """Return the first price a supplier asks: its reservation price plus its markup."""
    markup = 1 + persona.opening_markup_pct / 100
    return (persona.reservation_prices_usd[product] * markup).quantize(CENT, ROUND_HALF_UP)
