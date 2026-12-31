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
from backend.tests.negotiating import AGENT_KEY
from backend.tests.real_time import RealTime
from backend.tests.sign_in import PROJECT, published_keys
from backend.tests.supplier_sim import SECRET, SimStandIn


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    """Return an empty SQLite database."""
    return create_database(f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture(scope="session")
def seeded_file(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a SQLite file loaded from data/ once, to copy for each test."""
    file = tmp_path_factory.mktemp("seeded") / "seeded.db"
    engine = create_database(f"sqlite:///{file}")
    rebuild(engine)
    engine.dispose()
    return file


@pytest.fixture
def seeded(tmp_path: Path, seeded_file: Path) -> Engine:
    """Return a test's own SQLite database, loaded from data/."""
    return create_database(f"sqlite:///{shutil.copy(seeded_file, tmp_path)}")


@pytest.fixture
def client(seeded: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Return a client of the app, with a seeded database and a stand-in for Supabase's keys."""
    monkeypatch.setenv("VITE_SUPABASE_URL", PROJECT)
    monkeypatch.setenv("SUPPLIER_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("SOURCING_API_KEY", AGENT_KEY)
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: published_keys())
    app.dependency_overrides[get_engine] = lambda: seeded
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def sim(monkeypatch: pytest.MonkeyPatch) -> SimStandIn:
    """Return a stand-in for the Supplier Sim that receives every message sent to it."""
    stand_in = SimStandIn()
    monkeypatch.setattr("backend.runtime_calls.httpx2.post", stand_in.post)
    return stand_in


@pytest.fixture
def real_time(monkeypatch: pytest.MonkeyPatch) -> RealTime:
    """Return a stand-in for real time that passes only when a test says so."""
    return RealTime(monkeypatch)
