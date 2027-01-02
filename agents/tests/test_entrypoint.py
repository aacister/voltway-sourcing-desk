"""Tests of the agents' app, its connection to the backend and its tracing."""

from threading import Event

import pytest
from starlette.testclient import TestClient

from agents import connection, entrypoint
from agents.tracing import traced


@pytest.mark.parametrize(
    ("payload", "does"),
    [
        ({"operation": "resume_thread", "negotiation_id": "n-1"}, "carry_on"),
        ({"operation": "resume_event", "run_id": "n-1"}, "carry_on_event"),
        ({"operation": "resume_review", "review_id": "n-1"}, "carry_on_review"),
    ],
)
def test_work_is_accepted_before_it_is_done(
    monkeypatch: pytest.MonkeyPatch, payload: dict[str, str], does: str
) -> None:
    may_finish, finished = Event(), Event()
    asked: list[str] = []

    def work(id_: str) -> None:
        may_finish.wait(5)
        asked.append(id_)
        finished.set()

    monkeypatch.setattr(entrypoint, does, work)
    app = TestClient(entrypoint.app)
    assert app.post("/invocations", json=payload).json() == {"accepted": True}
    assert asked == []
    assert app.get("/ping").json()["status"] == "HealthyBusy"
    may_finish.set()
    assert finished.wait(5)
    assert asked == ["n-1"]


def test_an_unknown_operation_is_not_accepted() -> None:
    app = TestClient(entrypoint.app)
    assert app.post("/invocations", json={"operation": "award_contract"}).status_code >= 400


def test_the_backend_is_reached_with_the_agents_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOURCING_API", "http://127.0.0.1:8100")
    monkeypatch.setenv("SOURCING_API_KEY", "agent-key")
    connection.client.cache_clear()
    client = connection.client()
    connection.client.cache_clear()
    assert str(client.base_url).rstrip("/") == "http://127.0.0.1:8100"
    assert client.headers["X-API-Key"] == "agent-key"


def test_an_event_is_one_session_in_langfuse_when_it_is_set_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    assert traced("evt-001", "Negotiation", may_trace=True) == {}
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "public")
    monkeypatch.setattr("agents.tracing.CallbackHandler", lambda: "handler")
    assert traced("evt-001", "Negotiation", may_trace=False) == {}
    config = traced("evt-001", "Negotiation", may_trace=True)
    assert config.get("callbacks") == ["handler"]
    assert config.get("metadata") == {"langfuse_session_id": "evt-001"}
