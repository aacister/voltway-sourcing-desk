"""Suppliers' signed replies, as the Supplier Sim sends them."""

import hashlib
import hmac
import json
import time
from typing import Any

import httpx2
from fastapi.testclient import TestClient

from backend.tests.apps import AppStandIn

SECRET = "webhook-secret"
WEBHOOK = "/api/webhooks/supplier"
DUE = "2027-01-12T09:00:00Z"  # A day after evt-001 opens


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


def leave(client: TestClient, message: dict[str, Any], due_at: str = DUE) -> httpx2.Response:
    """Answer a message by ending the negotiation, which carries no offer."""
    reply = {"thread_id": message["thread_id"], "round": message["round"], "due_at": due_at}
    body = json.dumps(reply | {"text": "We are ending our part.", "offer": None}).encode()
    return client.post(WEBHOOK, content=body, headers=signed(body))


def answer(
    client: TestClient, message: dict[str, Any], due_at: str = DUE, unit_price: str = "3.01"
) -> httpx2.Response:
    """Answer a message that the Sim received."""
    body = reply_to(message["thread_id"], unit_price, message["round"], due_at)
    return client.post(WEBHOOK, content=body, headers=signed(body))


def answer_all(client: TestClient, sim: AppStandIn, due_at: str = DUE) -> None:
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
