"""Tests of receiving suppliers' replies."""

import json
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.heartbeat import beat
from backend.tests.approvals import THREE_CELL_SUPPLIERS, event, send_rfq
from backend.tests.apps import AppStandIn
from backend.tests.real_time import RealTime
from backend.tests.supplier_sim import WEBHOOK, answer, reply_to, signed


def _first_thread(client: TestClient) -> int:
    """Send an RFQ and return its first thread."""
    send_rfq(client, THREE_CELL_SUPPLIERS)
    return event(client)["threads"][0]["id"]


def test_a_signed_reply_is_recorded_once(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    body = reply_to(_first_thread(client))
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 204
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 409
    for message in sim.received:  # The clock waits for the others' answers, and refuses a second
        answer(client, message, "2027-01-30T09:00:00Z")
    real_time.pass_by(minutes=1)
    beat(seeded)
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 409
    thread = event(client)["threads"][0]
    assert thread["status"] == "negotiating"
    assert [m["sender"] for m in thread["messages"]] == ["voltway", "supplier"]
    assert thread["messages"][1]["offer"] == {
        "unit_price": "3.01",
        "currency": "USD",
        "quantity": 300000,
        "incoterm": "FOB",
        "lead_time_days": 45,
        "payment_terms_days": 30,
    }


def test_a_reply_that_is_not_properly_signed_is_refused(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    thread_id = _first_thread(client)
    body = reply_to(thread_id)
    json_only = {"Content-Type": "application/json"}
    refused = [
        (body, json_only),
        (body, signed(body, secret="wrong")),
        (body, signed(body, age=301)),
        (body, signed(body, age=-310)),
        (reply_to(thread_id, unit_price="1.00"), signed(body)),
        (body, json_only | {"X-Sourcing-Signature": "nonsense"}),
        (b"{not json", json_only),
    ]
    for sent, headers in refused:
        assert client.post(WEBHOOK, content=sent, headers=headers).status_code == 401
    real_time.pass_by(minutes=1)
    beat(seeded)
    assert len(event(client)["threads"][0]["messages"]) == 1


def test_a_signed_reply_must_still_be_a_reply(client: TestClient) -> None:
    body = b'{"thread_id": 1}'
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 422


def test_a_reply_can_arrive_while_the_rfq_is_still_being_sent(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    answers = []

    def answer_at_once(message: dict[str, Any]) -> None:
        answers.append(answer(client, message).status_code)

    sim.on_receipt = answer_at_once
    send_rfq(client, THREE_CELL_SUPPLIERS)
    assert answers == [204, 204, 204]
    real_time.pass_by(minutes=1)
    beat(seeded)
    assert {t["status"] for t in event(client)["threads"]} == {"negotiating"}


def test_a_reply_proves_that_the_message_was_delivered(client: TestClient, sim: AppStandIn) -> None:
    sim.stopped = True
    body = reply_to(_first_thread(client))
    client.post(WEBHOOK, content=body, headers=signed(body))
    delivered = [t["messages"][0]["delivered"] for t in event(client)["threads"]]
    assert delivered == [True, False, False]


def test_a_reply_to_nothing_is_refused(client: TestClient, sim: AppStandIn) -> None:
    thread_id = _first_thread(client)
    for body in (reply_to(999), reply_to(thread_id, round_number=2)):
        assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 409


def test_what_a_reply_cost_to_word_is_recorded_once_even_if_it_comes_too_late(
    client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime
) -> None:
    thread_id = _first_thread(client)
    used = {
        "model": "a/model",
        "instructions_version": "abc",
        "input_tokens": 300,
        "output_tokens": 40,
        "cost_usd": "0.0002",
    }
    for call_id, expected in (("gen-1", 204), ("gen-1", 409), ("gen-2", 409)):
        reply = json.loads(reply_to(thread_id)) | {"calls": [used | {"id": call_id}]}
        body = json.dumps(reply).encode()
        assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == expected
    found = event(client)
    assert found["costs"] == [{"role": "supplier", "cost_usd": "0.0004"}]
    assert Decimal(found["negotiations"][0]["cost_usd"]) == 0  # Not our negotiator's
