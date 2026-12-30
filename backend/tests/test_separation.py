"""The Supplier Sim's hidden limits stay out of reach of the buyer's code."""

from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
SOURCES = {".py", ".ts", ".tsx"}


def _code_in(*folders: str) -> list[Path]:
    """Return the source files in some folders, without the backend's own tests."""
    return [
        file
        for folder in folders
        for file in (ROOT / folder).rglob("*")
        if file.suffix in SOURCES and ROOT / "backend" / "tests" not in file.parents
    ]


def test_nothing_reads_the_personas() -> None:
    files = _code_in("backend", "dashboard/src", "e2e")
    assert ROOT / "e2e" / "settings.ts" in files
    for file in files:
        assert "personas" not in file.read_text(encoding="utf-8"), file


def test_nothing_imports_the_sim() -> None:
    files = _code_in("backend", "dashboard/src")
    assert ROOT / "backend" / "supplier_service.py" in files
    for file in files:
        assert "supplier_sim" not in file.read_text(encoding="utf-8"), file
