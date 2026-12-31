"""A stand-in for the Supplier Sim: it receives messages, and signs replies."""

import hashlib
import hmac
import json
import time
from collections.abc import Callable
from typing import Any

import httpx2
from fastapi.testclient import TestClient

SECRET = "webhook-secret"
WEBHOOK = "/api/webhooks/supplier"
DUE = "2027-01-12T09:00:00Z"  # A day after evt-001 opens


class SimStandIn:
    """Accepts each message, or refuses every connection when stopped."""

    def __init__(self) -> None:
        """Start with nothing received."""
        self.received: list[dict[str, Any]] = []
        self.stopped = False
        self.refused = 0
        self.on_receipt: Callable[[dict[str, Any]], object] = lambda _: None

    def post(self, url: str, json: dict[str, Any], timeout: float) -> httpx2.Response:
        """Take the place of httpx2.post."""
        request = httpx2.Request("POST", url)
        if self.stopped:
            self.refused += 1
            raise httpx2.ConnectError("refused", request=request)
        self.received.append(json)
        self.on_receipt(json)
        return httpx2.Response(200, json={"accepted": True}, request=request)


def reply_to(
    thread_id: int, unit_price: str = "3.01", round_number: int = 1, due_at: str = DUE
) -> bytes:
    """Return the body of a supplier's reply."""
    offer = {
        "unit_price": unit_price,
        "currency": "USD",
        "quantity": 300000,
        "incoterm": "FOB",
        "lead_time_days": 45,
        "payment_terms_days": 30,
    }
    reply = {"thread_id": thread_id, "round": round_number, "due_at": due_at}
    return json.dumps(reply | {"text": "Our quote.", "offer": offer}).encode()


def answer(
    client: TestClient, message: dict[str, Any], due_at: str = DUE, unit_price: str = "3.01"
) -> httpx2.Response:
    """Answer a message that the Sim received."""
    body = reply_to(message["thread_id"], unit_price, message["round"], due_at)
    return client.post(WEBHOOK, content=body, headers=signed(body))


def answer_all(client: TestClient, sim: SimStandIn, due_at: str = DUE) -> None:
    """Answer every message that the Sim received."""
    for message in sim.received:
        assert answer(client, message, due_at).status_code == 204


def signed(body: bytes, age: int = 0, secret: str = SECRET) -> dict[str, str]:
    """Return the headers of a body signed some seconds ago."""
    signed_at = int(time.time()) - age
    digest = hmac.new(secret.encode(), f"{signed_at}.".encode() + body, hashlib.sha256)
    return {
        "X-Sourcing-Signature": f"t={signed_at},v1={digest.hexdigest()}",
        "Content-Type": "application/json",
    }
