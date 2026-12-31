"""Tests of the opening quotes and of answering a message."""

import json
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx2
import pytest
from starlette.testclient import TestClient

from supplier_sim.concession import opening_price
from supplier_sim.entrypoint import app
from supplier_sim.personas import FILE, persona
from supplier_sim.timing import due_at
from supplier_sim.webhook import signature

PACKAGE = Path(__file__).parent.parent
SENT_AT = "2027-01-11T09:00:00Z"


def _message(supplier_id: str) -> dict[str, Any]:
    """Return an RFQ as the Sourcing Desk delivers it."""
    rfq = {"product": "cell-21700", "quantity": 300000, "currency": "USD"}
    return {
        "operation": "deliver_message",
        "thread_id": 7,
        "round": 1,
        "sent_at": SENT_AT,
        "supplier_id": supplier_id,
        "text": "Please quote.",
        "rfq": rfq,
    }


@pytest.mark.parametrize(
    ("supplier_id", "price"),
    [("kestrel-cells", "3.01"), ("hanbit-energy", "3.28"), ("mizuho-ridge-cells", "3.42")],
)
def test_the_opening_price_is_the_reservation_price_plus_the_markup(
    supplier_id: str, price: str
) -> None:
    assert opening_price(persona(supplier_id), "cell-21700") == Decimal(price)


def test_no_opening_price_is_below_a_reservation_price() -> None:
    for record in json.loads(FILE.read_text(encoding="utf-8")):
        supplier = persona(record["supplier_id"])
        for product, reservation in supplier.reservation_prices_usd.items():
            assert opening_price(supplier, product) > reservation


def test_a_message_is_accepted_then_answered_by_webhook(monkeypatch: pytest.MonkeyPatch) -> None:
    posted = []

    def post(url: str, content: bytes, headers: dict[str, str]) -> httpx2.Response:
        posted.append((url, content, headers))
        return httpx2.Response(204, request=httpx2.Request("POST", url))

    monkeypatch.setattr("supplier_sim.webhook.httpx2.post", post)
    monkeypatch.setenv("SUPPLIER_WEBHOOK_SECRET", "a-secret")
    client = TestClient(app)
    accepted = client.post("/invocations", json=_message("kestrel-cells"))
    assert accepted.json() == {"accepted": True}
    deadline = time.monotonic() + 5
    while client.get("/ping").json()["status"] != "Healthy" and time.monotonic() < deadline:
        time.sleep(0.01)

    [(url, content, headers)] = posted
    assert url.endswith("/api/webhooks/supplier")
    signed_at = int(headers["X-Sourcing-Signature"].split(",")[0].removeprefix("t="))
    assert headers["X-Sourcing-Signature"] == signature(content, signed_at)
    reply = json.loads(content)
    assert (reply["thread_id"], reply["round"]) == (7, 1)
    assert datetime.fromisoformat(reply["due_at"]) > datetime.fromisoformat(SENT_AT)
    assert reply["offer"] == {
        "unit_price": "3.01",
        "currency": "USD",
        "quantity": 300000,
        "incoterm": "FOB",
        "lead_time_days": 45,
        "payment_terms_days": 30,
    }
    assert "300,000 units of cell-21700 at 3.01 USD each" in reply["text"]
    assert "2.55" not in content.decode()


def test_a_message_to_an_unknown_supplier_is_not_accepted() -> None:
    refused = TestClient(app).post("/invocations", json=_message("no-such-supplier"))
    assert refused.status_code == 500


def test_the_sim_imports_nothing_from_the_buyers_side() -> None:
    for file in PACKAGE.glob("*.py"):
        text = file.read_text(encoding="utf-8")
        assert "from backend" not in text and "from agents" not in text, file


def test_suppliers_take_4_to_72_hours_and_differ() -> None:
    sent_at = datetime.fromisoformat(SENT_AT)
    suppliers = [record["supplier_id"] for record in json.loads(FILE.read_text(encoding="utf-8"))]
    waits = {(s, r): due_at(s, r, sent_at) - sent_at for s in suppliers for r in range(1, 7)}
    assert all(timedelta(hours=4) <= wait <= timedelta(hours=72) for wait in waits.values())
    assert len(set(waits.values())) > 40
    assert waits["kestrel-cells", 1] == due_at("kestrel-cells", 1, sent_at) - sent_at
