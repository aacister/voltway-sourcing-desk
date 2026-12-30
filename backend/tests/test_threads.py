"""Tests of delivering messages and receiving suppliers' replies."""

from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, QueuePool, update

from backend.tables import suppliers
from backend.tests.approvals import THREE_CELL_SUPPLIERS, approve, event
from backend.tests.sign_in import TOMAS, signed_in
from backend.tests.supplier_sim import SimStandIn, reply_to, signed

WEBHOOK = "/api/webhooks/supplier"


def _first_thread(client: TestClient) -> int:
    """Send an RFQ and return its first thread."""
    approve(client, THREE_CELL_SUPPLIERS)
    return event(client)["threads"][0]["id"]


def _resend(client: TestClient, message_id: int, email: str = "") -> Response:
    """Ask for a message to be sent again."""
    headers = signed_in(email) if email else signed_in()
    return client.post(f"/api/messages/{message_id}/resend", headers=headers)


def test_a_signed_reply_is_recorded_once(client: TestClient, sim: SimStandIn) -> None:
    body = reply_to(_first_thread(client))
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 204
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 409
    thread = event(client)["threads"][0]
    assert thread["status"] == "quoted"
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
    client: TestClient, sim: SimStandIn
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
    assert len(event(client)["threads"][0]["messages"]) == 1


def test_a_signed_reply_must_still_be_a_reply(client: TestClient) -> None:
    body = b'{"thread_id": 1}'
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 422


def test_a_reply_can_arrive_while_the_rfq_is_still_being_sent(
    client: TestClient, sim: SimStandIn
) -> None:
    answers = []

    def answer(message: dict[str, Any]) -> None:
        body = reply_to(message["thread_id"])
        answers.append(client.post(WEBHOOK, content=body, headers=signed(body)).status_code)

    sim.on_receipt = answer
    approve(client, THREE_CELL_SUPPLIERS)
    assert answers == [204, 204, 204]
    assert {t["status"] for t in event(client)["threads"]} == {"quoted"}


def test_a_reply_proves_that_the_message_was_delivered(client: TestClient, sim: SimStandIn) -> None:
    sim.stopped = True
    body = reply_to(_first_thread(client))
    client.post(WEBHOOK, content=body, headers=signed(body))
    delivered = [[m["delivered"] for m in t["messages"]] for t in event(client)["threads"]]
    assert delivered == [[True, True], [False], [False]]


def test_no_database_connection_is_held_while_a_supplier_is_reached(
    client: TestClient, sim: SimStandIn, seeded: Engine
) -> None:
    held = []

    def count_connections(_: object) -> None:
        assert isinstance(seeded.pool, QueuePool)
        held.append(seeded.pool.checkedout())

    sim.on_receipt = count_connections
    _first_thread(client)
    _resend(client, event(client)["threads"][0]["messages"][0]["id"])
    assert held == [0, 0, 0, 0]


def test_a_reply_to_no_thread_is_refused(client: TestClient) -> None:
    body = reply_to(999)
    assert client.post(WEBHOOK, content=body, headers=signed(body)).status_code == 409


def test_a_message_that_was_not_delivered_can_be_sent_again(
    client: TestClient, sim: SimStandIn
) -> None:
    sim.stopped = True
    assert approve(client, THREE_CELL_SUPPLIERS).status_code == 204
    waiting = event(client)
    assert waiting["status"] == "negotiating"
    sent = [t["messages"][0] for t in waiting["threads"]]
    assert [m["delivered"] for m in sent] == [False, False, False]

    assert _resend(client, sent[0]["id"]).status_code == 502
    sim.stopped = False
    assert _resend(client, sent[0]["id"]).status_code == 204
    after = [t["messages"][0]["delivered"] for t in event(client)["threads"]]
    assert after == [True, False, False]
    first = waiting["threads"][0]
    assert [(m["thread_id"], m["text"]) for m in sim.received] == [(first["id"], sent[0]["text"])]


def test_only_the_category_manager_sends_again(client: TestClient, sim: SimStandIn) -> None:
    _first_thread(client)
    message_id = event(client)["threads"][0]["messages"][0]["id"]
    assert _resend(client, message_id, TOMAS).status_code == 403
    assert _resend(client, 999).status_code == 404
    assert len(sim.received) == 3


def test_an_answered_supplier_is_not_sent_the_message_again(
    client: TestClient, sim: SimStandIn
) -> None:
    body = reply_to(_first_thread(client))
    client.post(WEBHOOK, content=body, headers=signed(body))
    asked, answered = event(client)["threads"][0]["messages"]
    assert _resend(client, asked["id"]).status_code == 409
    assert _resend(client, answered["id"]).status_code == 404
    assert len(sim.received) == 3


def test_a_supplier_blocked_since_is_sent_nothing(
    client: TestClient, sim: SimStandIn, seeded: Engine
) -> None:
    _first_thread(client)
    with seeded.begin() as connection:
        connection.execute(update(suppliers).values(status="blocked"))
    refused = _resend(client, event(client)["threads"][0]["messages"][0]["id"])
    assert refused.status_code == 422
    assert "POL-3.3" in refused.json()["detail"]
    assert len(sim.received) == 3
