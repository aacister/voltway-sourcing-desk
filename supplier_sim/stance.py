"""What a supplier's reply does, decided in code before anything is put into words."""

from enum import StrEnum

from supplier_sim.concession import Position, position_after
from supplier_sim.conversation import DeliverMessage, Offer
from supplier_sim.personas import Style, persona

BLUFF_ROUND = 3  # Early, with rounds left to move again


class Stance(StrEnum):
    """What a reply does."""

    QUOTING = "quoting"
    AGREEING = "agreeing"  # To our price
    SHORT = "short"  # It can't supply the whole quantity
    BLUFFING = "bluffing"  # It calls a price final that isn't
    HOLDING = "holding"
    MOVING = "moving"
    LEAVING = "leaving"


def stance_of(message: DeliverMessage, position: Position, offer: Offer | None) -> Stance:
    """Return what the answer to a message does."""
    if offer is None:
        return Stance.LEAVING
    if not message.offers:
        return Stance.QUOTING
    if offer.quantity < message.rfq.quantity:
        return Stance.SHORT
    if message.offers[-1].unit_price >= offer.unit_price:
        return Stance.AGREEING
    supplier = persona(message.supplier_id)
    if supplier.style == Style.BLUFFER and message.round == BLUFF_ROUND:
        return Stance.BLUFFING
    before = position_after(supplier, message.rfq.product, message.offers[:-1])
    return Stance.HOLDING if before.price == position.price else Stance.MOVING
