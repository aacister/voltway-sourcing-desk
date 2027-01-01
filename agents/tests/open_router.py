"""A stand-in for OpenRouter, at the network's edge."""

import json
from collections.abc import Callable
from decimal import Decimal
from itertools import count
from typing import Any

import httpx2

COST = 0.0000107


class OpenRouterStandIn:
    """Answers each request with what `answer` makes of the negotiator's document."""

    def __init__(self) -> None:
        """Start with a model that walks away."""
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
            "id": f"gen-{number}",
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
