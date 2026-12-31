"""When a supplier answers, in simulated time."""

import hashlib
from datetime import datetime, timedelta

SHORTEST_HOURS = 4
LONGEST_HOURS = 72


def due_at(supplier_id: str, round_number: int, sent_at: datetime) -> datetime:
    """Return when an answer is due. A supplier takes as long over a round every time."""
    digest = hashlib.sha256(f"{supplier_id} {round_number}".encode()).digest()
    spread = int.from_bytes(digest) % (LONGEST_HOURS - SHORTEST_HOURS + 1)
    return sent_at + timedelta(hours=SHORTEST_HOURS + spread)
