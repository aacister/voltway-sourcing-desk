"""Fixtures shared by the agents' tests."""

import httpx2
import pytest

from agents.tests.open_router import OpenRouterStandIn


@pytest.fixture
def open_router(monkeypatch: pytest.MonkeyPatch) -> OpenRouterStandIn:
    """Return a stand-in for every model."""
    stand_in = OpenRouterStandIn()
    transport = httpx2.HTTPTransport
    monkeypatch.setattr(transport, "handle_request", lambda _, request: stand_in.handle(request))
    monkeypatch.setenv("OPENROUTER_API_KEY", "open-router-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    return stand_in
