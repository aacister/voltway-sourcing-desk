"""Fixtures shared by the backend tests."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.database import create_database
from backend.dependencies import get_engine
from backend.main import app
from backend.seed import rebuild
from backend.tests.analyzing import Analyst
from backend.tests.approvals import AGENT_KEY
from backend.tests.apps import AppStandIn, AppStandIns
from backend.tests.held_out import HELD_OUT
from backend.tests.real_time import RealTime
from backend.tests.sign_in import PROJECT, published_keys
from backend.tests.supplier_sim import SECRET


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    """Return an empty SQLite database."""
    return create_database(f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture(scope="session")
def seeded_file(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a SQLite file loaded from data/ once, to copy for each test."""
    file = tmp_path_factory.mktemp("seeded") / "seeded.db"
    engine = create_database(f"sqlite:///{file}")
    rebuild(engine, HELD_OUT)
    engine.dispose()
    return file


@pytest.fixture
def seeded(tmp_path: Path, seeded_file: Path) -> Engine:
    """Return a test's own SQLite database, loaded from data/."""
    return create_database(f"sqlite:///{shutil.copy(seeded_file, tmp_path)}")


@pytest.fixture
def client(
    seeded: Engine, apps: AppStandIns, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """Return a client of the app, with a seeded database and stand-ins for all it reaches."""
    monkeypatch.setenv("VITE_SUPABASE_URL", PROJECT)
    monkeypatch.setenv("SUPPLIER_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("SOURCING_API_KEY", AGENT_KEY)
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: published_keys())
    app.dependency_overrides[get_engine] = lambda: seeded
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def apps(monkeypatch: pytest.MonkeyPatch) -> AppStandIns:
    """Return stand-ins for the apps that the backend sends work to."""
    stand_ins = AppStandIns()
    monkeypatch.setattr("backend.runtime_calls.httpx2.post", stand_ins.post)
    return stand_ins


@pytest.fixture
def sim(apps: AppStandIns) -> AppStandIn:
    """Return a stand-in for the Supplier Sim that receives every message sent to it."""
    return apps.sim


@pytest.fixture
def agents(apps: AppStandIns) -> AppStandIn:
    """Return a stand-in for the buyer agents that is told of every turn."""
    return apps.agents


@pytest.fixture
def analyst(client: TestClient, sim: AppStandIn, seeded: Engine, real_time: RealTime) -> Analyst:
    """Return evt-001 with its RFQ sent to three suppliers, ready to be negotiated and analyzed."""
    return Analyst(client, sim, seeded, real_time)


@pytest.fixture
def real_time(monkeypatch: pytest.MonkeyPatch) -> RealTime:
    """Return a stand-in for real time that passes only when a test says so."""
    return RealTime(monkeypatch)
