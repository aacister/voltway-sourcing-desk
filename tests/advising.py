"""Stand-ins that advise on the fixed awards, and change their minds."""

import json
from typing import Any

from agents.tests.open_router import hear_everyone, steady_judge


class Advisers:
    """Plays an analyst that wavers, a review that prefers the second offer then, and the judge."""

    def __init__(self) -> None:
        """Nothing has been asked yet."""
        self.asked = 0
        self.judged: list[dict[str, Any]] = []

    def __call__(self, document: dict[str, Any]) -> dict[str, Any]:
        """Play whichever role is asked."""
        if "recommendation" in document:
            self.judged.append(document)
            # A grade that depends on the advice alone, so that it can be worked out again
            return steady_judge(document) | {"grade": grade_of(document["recommendation"])}
        if "review" in document:
            return _review(document)
        offers = document["analysis"]["offers"]
        place = (0, 0, 1, 1, 0, 0, 1, 0, 2, 0, 1)[self.asked % 11]
        self.asked += 1
        chosen = offers[min(place, len(offers) - 1)]["cost"]
        return {
            "supplier_id": chosen["supplier_id"],
            "explanation": f"{chosen['supplier_name']} serves us best.",
            "citations": ["POL-6.2"],
        }


def grade_of(recommendation: dict[str, Any]) -> int:
    """Return the grade for some advice: a different one for most suppliers."""
    return 1 + len(json.dumps(recommendation)) % 5


def _review(document: dict[str, Any]) -> dict[str, Any]:
    """Have everyone speak, then agree with the analyst, or advise no award if it wavered."""
    turn = hear_everyone(document)
    known = document["review"]
    wavered = known["recommendation"]["supplier_id"] != known["offers"][0]["supplier_id"]
    if turn["next_step"]["kind"] == "conclude" and wavered:
        turn["next_step"]["supplier_id"] = None
    return turn
