"""What a valid RFQ is, whether the planner drafted it or the category manager corrected it."""

from datetime import date

from pydantic import BaseModel

from backend.eligibility import CERTIFICATIONS, WHO_QUALIFIES
from backend.fairness import deadline_refusals
from backend.offers import MAX_PAYMENT_DAYS, MIN_PAYMENT_DAYS, PAYMENT_TERMS
from backend.products import Product
from backend.refusal import Refusal

CONTENTS = "POL-2.1"
CURRENCY = "USD"
MAX_QUANTITY = 10_000_000


class Terms(BaseModel):
    """What an RFQ asks for, apart from the product."""

    specs: dict[str, str | bool | int | float]
    quantity: int
    required_certifications: list[str]
    ship_to: str
    delivery_by: date
    quote_deadline: date
    payment_terms_days: int


def rfq_refusals(terms: Terms, product: Product, today: date) -> list[Refusal]:
    """Return every reason the RFQ may not go to suppliers."""
    missing = [c for c in product.certifications if c not in terms.required_certifications]
    blank = [name for name, value in terms.specs.items() if not str(value).strip()]
    checks = [
        (
            not 1 <= terms.quantity <= MAX_QUANTITY,
            CONTENTS,
            f"The quantity must be 1 to {MAX_QUANTITY:,}",
        ),
        (not terms.ship_to.strip(), CONTENTS, "The RFQ must say where to deliver"),
        (not terms.specs, CONTENTS, "The RFQ must state the product's specifications"),
        (bool(blank), CONTENTS, f"These specifications are blank: {', '.join(blank)}"),
        (
            bool(missing),
            CERTIFICATIONS,
            f"{product.name} must be certified to {', '.join(missing)}",
        ),
        (
            not MIN_PAYMENT_DAYS <= terms.payment_terms_days <= MAX_PAYMENT_DAYS,
            PAYMENT_TERMS,
            f"Payment must be net {MIN_PAYMENT_DAYS} to net {MAX_PAYMENT_DAYS} days",
        ),
        (
            terms.delivery_by <= terms.quote_deadline,
            WHO_QUALIFIES,
            "The delivery date must be after the quote deadline",
        ),
    ]
    broken = [Refusal(section, reason) for failed, section, reason in checks if failed]
    return [*broken, *deadline_refusals(terms.quote_deadline, today)]
