"""The same RFQ and deadline for every invited supplier, with time enough to quote (POL-3.4)."""

from datetime import date

from backend.refusal import Refusal

MIN_DAYS_TO_QUOTE = 14
SAME_FOR_ALL = "POL-3.4"


def deadline_refusals(quote_deadline: date, today: date) -> list[Refusal]:
    """Return why suppliers would have too little time, if they would."""
    days = (quote_deadline - today).days
    if days >= MIN_DAYS_TO_QUOTE:
        return []
    reason = f"Suppliers need at least {MIN_DAYS_TO_QUOTE} days to quote, and have {days}"
    return [Refusal(SAME_FOR_ALL, reason)]
