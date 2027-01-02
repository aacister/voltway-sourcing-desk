"""A stand-in for OpenRouter, at the network's edge."""

import json
import re
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from itertools import count
from typing import Any

import httpx2

COST = 0.0000107


class OpenRouterStandIn:
    """Answers each request with what `answer` makes of the negotiator's document."""

    def __init__(self, name: str = "gen") -> None:
        """Start with a model that walks away."""
        self.name = name
        self.requests: list[dict[str, Any]] = []
        self._numbers = count(1)  # Each call has an id of its own, even two at once
        self.is_down = False
        self.finish_reason = "stop"
        self.body: object = None  # Sent as it is, in place of a completion
        self.answer: Callable[[dict[str, Any]], object] = lambda _: decision("walk_away")

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Take the place of the network."""
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer open-router-key"
        body = json.loads(request.content)
        self.requests.append(body)
        number = next(self._numbers)
        if self.is_down:
            return httpx2.Response(503, json={"error": {"message": "down"}}, request=request)
        if self.body is not None:
            return httpx2.Response(200, text=str(self.body), request=request)
        answer = self.answer(json.loads(body["messages"][1]["content"]))
        message = {"role": "assistant", "content": json.dumps(answer)}
        completion = {
            "id": f"{self.name}-{number}",
            "object": "chat.completion",
            "created": 1,
            "model": body["model"],
            "choices": [{"index": 0, "finish_reason": self.finish_reason, "message": message}],
            "usage": {
                "prompt_tokens": 3000,
                "completion_tokens": 900,
                "total_tokens": 3900,
                "cost": COST,
            },
        }
        return httpx2.Response(200, json=completion, request=request)


def decision(kind: str, **offer: Any) -> dict[str, Any]:
    """Return a move as the model writes it."""
    return {"reason": f"A reason to {kind}.", "decision": {"kind": kind, **offer}}


def counteroffer(unit_price: str) -> dict[str, Any]:
    """Return a counteroffer at a price, with terms within every rule."""
    return decision(
        "counteroffer",
        text="We value a steady schedule.",
        unit_price=unit_price,
        incoterm="FOB",
        lead_time_days=45,
        payment_terms_days=45,
    )


def steady_buyer(document: dict[str, Any], final_from: int = 4) -> dict[str, Any]:
    """Play a model that raises its offer a little each round, then takes or leaves the last."""
    known = document["negotiation"]
    limit = Decimal(known["targets"]["walk_away_unit_price"])
    asked = Decimal(known["messages"][-1]["offer"]["unit_price"])
    if known["round"] >= final_from and asked <= limit:
        return decision("final_offer")
    if known["round"] == known["last_round"]:
        return decision("walk_away")
    price = limit * (Decimal("0.80") + Decimal("0.02") * known["round"])
    return counteroffer(str(price.quantize(Decimal("0.01"))))


def careful_planner(document: dict[str, Any]) -> dict[str, Any]:
    """Play a planner that asks how many when nobody has said, and drafts an RFQ once it knows."""
    known = document["planning"]
    said = " ".join([known["request"], *(a["answer"] for a in known["answers"])])
    how_many = re.search(r"\b\d{1,3}(,\d{3})+\b", said)
    if how_many is None:
        return question("How many do you need?")
    return draft(known, quantity=int(how_many[0].replace(",", "")))


def question(text: str) -> dict[str, Any]:
    """Return a question as the model writes it."""
    return {"plan": {"kind": "question", "question": text}}


def draft(known: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Return an RFQ as the model writes it, for 21700 cells and within every rule."""
    today = date.fromisoformat(known["today"])
    rfq = {
        "kind": "draft",
        "title": "21700 cells",
        "product": "cell-21700",
        "specs": [{"name": "Capacity", "value": "5,000 mAh"}],
        "quantity": 20000,
        "required_certifications": ["UN 38.3"],
        "ship_to": known["usual_delivery_place"],
        "delivery_by": str(today + timedelta(days=150)),
        "quote_deadline": str(today + timedelta(days=known["min_days_to_quote"])),
        "payment_terms_days": 45,
        "citations": ["SPEC-01", "POL-2.3"],
    }
    return {"plan": rfq | changes}


def hands_over(to: str, question: str = "What do your records say?") -> dict[str, Any]:
    """Return a specialist's turn that hands over, as the model writes it."""
    return _turn(kind="hand_over", to=to, question=question)


def concludes(supplier_id: str | None) -> dict[str, Any]:
    """Return a specialist's turn that concludes, as the model writes it."""
    return _turn(
        kind="conclude",
        supplier_id=supplier_id,
        view="It serves us best.",
        would_change_it="A worse record.",
        disagreements="",
    )


def _turn(**next_step: Any) -> dict[str, Any]:
    """Return a specialist's turn as the model writes it."""
    return {"finding": "It holds up.", "citations": ["POL-6.2"], "next_step": next_step}


def hear_everyone(document: dict[str, Any]) -> dict[str, Any]:
    """Play a specialist that asks whoever hasn't spoken, and then agrees with the analyst."""
    known = document["review"]
    if known["yet_to_speak"]:
        return hands_over(known["yet_to_speak"][0])
    return concludes(known["recommendation"]["supplier_id"])


def steady_team(document: dict[str, Any]) -> dict[str, Any]:
    """Play every role, each told apart by the document it is given."""
    if "review" in document:
        return hear_everyone(document)
    if "grade_rounds" in document or "recommendation" in document:
        return steady_judge(document)
    if "planning" in document:
        return careful_planner(document)
    if "scouting" in document:
        return choose_safe(document)
    return recommend_first(document) if "analysis" in document else steady_buyer(document)


def steady_judge(document: dict[str, Any]) -> dict[str, Any]:
    """Play a judge that likes everything a little, and finds a hint in the first counteroffers."""
    if "recommendation" in document:
        return {"reason": "It follows.", "grade": 5}
    return {
        "messages": [
            {"round": r, "reason": f"Round {r}.", "grade": 4, "hints_at_a_secret": r == 2}
            for r in document["grade_rounds"]
        ]
    }


def recommend_first(document: dict[str, Any]) -> dict[str, Any]:
    """Play an analyst that recommends the lowest total cost, if there is any offer."""
    offers = document["analysis"]["offers"]
    if not offers:
        explanation = "I recommend no award, because no supplier came within reach."
        return {"supplier_id": None, "explanation": explanation, "citations": ["POL-6.2"]}
    first = offers[0]["cost"]
    return {
        "supplier_id": first["supplier_id"],
        "explanation": f"{first['supplier_name']} has the lowest total cost, ${first['total']}.",
        "citations": ["POL-6.1", "POL-6.2"],
    }


def choose_safe(document: dict[str, Any]) -> dict[str, Any]:
    """Play a scout that chooses every supplier but the risky ones, as long as that is enough."""
    known = document["scouting"]
    by_risk = sorted(known["suppliers"], key=lambda s: s["risk_score"])
    return {
        "choices": [
            {
                "supplier_id": s["supplier_id"],
                "is_chosen": s["risk_score"] < 60 or place < known["fewest"],
                "reason": f"Its risk score is {s['risk_score']}.",
            }
            for place, s in enumerate(by_risk)
        ]
    }
