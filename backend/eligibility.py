"""Who may be invited to an event, under the procurement policy."""

from dataclasses import dataclass

from backend.refusal import Refusal
from backend.statuses import SupplierStatus
from backend.supplier_records import Supplier

MIN_SUPPLIERS = 3
MAX_SUPPLIERS = 5
HIGH_RISK_SCORE = 60
HOW_MANY = "POL-3.1"
CERTIFICATIONS = "POL-2.3"
WHO_QUALIFIES = "POL-3.2"
BLOCKED = "POL-3.3"


@dataclass(frozen=True)
class Need:
    """What an event asks of a supplier."""

    category: str
    quantity: int
    certifications: list[str]
    days_to_deliver: int  # From the quote deadline, before which no offer is agreed


def refusals(supplier: Supplier, need: Need, transit_days: int) -> list[Refusal]:
    """Return every reason the supplier may not be invited. None means it qualifies."""
    days = supplier.lead_time_days + transit_days
    missing = [c for c in need.certifications if c not in supplier.certifications]
    checks = [
        (supplier.status == SupplierStatus.BLOCKED, BLOCKED, "Blocked"),
        (supplier.category != need.category, WHO_QUALIFIES, "Supplies a different category"),
        (bool(missing), CERTIFICATIONS, f"Lacks {', '.join(missing)}"),
        (
            supplier.min_order_quantity > need.quantity,
            WHO_QUALIFIES,
            f"Minimum order is {supplier.min_order_quantity:,}",
        ),
        (
            days > need.days_to_deliver,
            WHO_QUALIFIES,
            f"Needs {days} days to deliver, and has {need.days_to_deliver} from the quote deadline",
        ),
    ]
    return [Refusal(section, reason) for refused, section, reason in checks if refused]


def blocked_refusal(supplier: Supplier) -> Refusal | None:
    """Return why nothing may be sent to a supplier that is blocked now, whatever it was before."""
    if supplier.status != SupplierStatus.BLOCKED:
        return None
    return Refusal(BLOCKED, f"{supplier.name} is blocked")


def shortage_refusals(qualifying: int, reason: str | None) -> list[Refusal]:
    """Return why an RFQ can't go on with so few suppliers, unless a reason covers it."""
    if qualifying == 0:
        return [Refusal(HOW_MANY, "No supplier qualifies for this RFQ")]
    if qualifying < MIN_SUPPLIERS and not reason:
        return [Refusal(HOW_MANY, f"Going on when only {qualifying} qualify needs a reason")]
    return []


def number_refusals(chosen: int, qualifying: int) -> list[Refusal]:
    """Return what is wrong with the number of suppliers invited, of those that qualify."""
    fewest = min(MIN_SUPPLIERS, qualifying)
    if not fewest <= chosen <= MAX_SUPPLIERS:
        return [Refusal(HOW_MANY, f"Invite {fewest} to {MAX_SUPPLIERS} suppliers")]
    return []


def needs_risk_reason(supplier: Supplier) -> bool:
    """Return whether inviting the supplier needs a recorded reason (POL-3.2)."""
    return supplier.risk_score >= HIGH_RISK_SCORE
