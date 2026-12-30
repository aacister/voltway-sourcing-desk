"""Who may be invited to an event, under the procurement policy."""

from dataclasses import dataclass

from backend.statuses import SupplierStatus
from backend.supplier_records import Supplier

HIGH_RISK_SCORE = 60
CERTIFICATIONS = "POL-2.3"
WHO_QUALIFIES = "POL-3.2"
BLOCKED = "POL-3.3"


@dataclass(frozen=True)
class Need:
    """What an event asks of a supplier."""

    category: str
    quantity: int
    certifications: list[str]


@dataclass(frozen=True)
class Refusal:
    """Why a supplier may not be invited, and the policy section that says so."""

    section: str
    reason: str


def refusals(supplier: Supplier, need: Need) -> list[Refusal]:
    """Return every reason the supplier may not be invited. None means it qualifies."""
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
    ]
    return [Refusal(section, reason) for refused, section, reason in checks if refused]


def needs_risk_reason(supplier: Supplier) -> bool:
    """Return whether inviting the supplier needs a recorded reason (POL-3.2)."""
    return supplier.risk_score >= HIGH_RISK_SCORE
