"""What price a supplier asks for, computed in code."""

from decimal import ROUND_HALF_UP, Decimal

from supplier_sim.personas import Persona

CENT = Decimal("0.01")


def asking_price(persona: Persona, product: str, round_number: int) -> Decimal:
    """Return the price a supplier asks in a round, the first being its opening price."""
    reservation = persona.reservation_prices_usd[product]
    opening = (reservation * (1 + persona.opening_markup_pct / 100)).quantize(CENT, ROUND_HALF_UP)
    given_up = persona.concession_curve[round_number - 1]
    return (opening - (opening - reservation) * given_up).quantize(CENT, ROUND_HALF_UP)
