"""Fixtures shared by the backend tests."""

import shutil
from pathlib import Path

import pytest
from sqlalchemy import Engine

from backend.database import create_database
from backend.seed import rebuild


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
