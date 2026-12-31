"""Joins the real agents, backend and Supplier Sim, with a stand-in for the model."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from agents.tests.conftest import open_router
from agents.tests.open_router import OpenRouterStandIn
from backend.main import app
from backend.tests.apps import AppStandIns
from backend.tests.conftest import apps, client, real_time, seeded, seeded_file
from backend.tests.negotiating import AGENT_KEY
from backend.tests.real_time import RealTime
from tests.desk import Desk, restart

__all__ = ["apps", "client", "open_router", "real_time", "seeded", "seeded_file"]


@pytest.fixture
def desk(
    client: TestClient,
    apps: AppStandIns,
    seeded: Engine,
    real_time: RealTime,
    open_router: OpenRouterStandIn,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Desk]:
    """Return the whole Sourcing Desk, on one SQLite file."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{seeded.url.database}")
    agents_client = TestClient(app, headers={"X-API-Key": AGENT_KEY})
    monkeypatch.setattr("agents.connection.client", lambda: agents_client)
    restart()
    yield Desk(client, apps, seeded, real_time, open_router)
    restart()
