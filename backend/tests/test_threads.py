"""Tests of delivering messages, and sending one again."""

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, QueuePool, update

from backend.tables import suppliers
from backend.tests.approvals import THREE_CELL_SUPPLIERS, approve, event
from backend.tests.sign_in import TOMAS, signed_in
from backend.tests.supplier_sim import SimStandIn


def _resend(client: TestClient, message_id: int, email: str = "") -> Response:
    """Ask for a message to be sent again."""
    headers = signed_in(email) if email else signed_in()
    return client.post(f"/api/messages/{message_id}/resend", headers=headers)


def test_no_database_connection_is_held_while_a_supplier_is_reached(
    client: TestClient, sim: SimStandIn, seeded: Engine
) -> None:
    held = []

    def count_connections(_: object) -> None:
        assert isinstance(seeded.pool, QueuePool)
        held.append(seeded.pool.checkedout())

    sim.on_receipt = count_connections
    approve(client, THREE_CELL_SUPPLIERS)
    assert held == [0, 0, 0]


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
    assert _resend(client, sent[0]["id"]).status_code == 409
    first = waiting["threads"][0]
    assert [(m["thread_id"], m["text"]) for m in sim.received] == [(first["id"], sent[0]["text"])]


def test_only_the_category_manager_sends_again(client: TestClient, sim: SimStandIn) -> None:
    sim.stopped = True
    approve(client, THREE_CELL_SUPPLIERS)
    sim.stopped = False
    message_id = event(client)["threads"][0]["messages"][0]["id"]
    assert _resend(client, message_id, TOMAS).status_code == 403
    assert _resend(client, 999).status_code == 404
    assert sim.received == []


def test_a_supplier_blocked_since_is_sent_nothing(
    client: TestClient, sim: SimStandIn, seeded: Engine
) -> None:
    sim.stopped = True
    approve(client, THREE_CELL_SUPPLIERS)
    sim.stopped = False
    with seeded.begin() as connection:
        connection.execute(update(suppliers).values(status="blocked"))
    refused = _resend(client, event(client)["threads"][0]["messages"][0]["id"])
    assert refused.status_code == 422
    assert "POL-3.3" in refused.json()["detail"]
    assert sim.received == []
