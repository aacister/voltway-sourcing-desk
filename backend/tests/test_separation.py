"""The Supplier Sim's hidden limits stay out of reach of the buyer's code."""

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
SOURCES = {".py", ".ts", ".tsx"}
SCORERS = ("scoring", "evaluation_scores", "evaluations")


def _code_in(*folders: str) -> list[Path]:
    """Return the source files in some folders, without their own tests."""
    return [
        file
        for folder in folders
        for file in (ROOT / folder).rglob("*")
        if file.suffix in SOURCES and "tests" not in file.relative_to(ROOT / folder).parts[:1]
    ]


def _imports(file: Path, *packages: str) -> bool:
    """Say whether a Python file imports from any of the packages."""
    pattern = rf"^\s*(from|import) ({'|'.join(packages)})\b"
    return re.search(pattern, file.read_text(encoding="utf-8"), re.M) is not None


def test_nothing_reads_the_personas() -> None:
    files = _code_in("agents", "backend", "dashboard/src", "e2e")
    assert ROOT / "e2e" / "settings.ts" in files
    for file in files:
        assert "personas" not in file.read_text(encoding="utf-8"), file


def test_only_the_scoring_imports_from_the_sim_and_only_its_limits() -> None:
    scorers = {ROOT / "backend" / f"{name}.py" for name in SCORERS}
    files = _code_in("agents", "backend", "dashboard/src")
    assert scorers <= set(files)
    for file in files:
        text = file.read_text(encoding="utf-8")
        if file in scorers:
            text = text.replace("from supplier_sim.limits import", "")
        assert "supplier_sim" not in text, file


def test_the_agents_and_the_backend_meet_only_over_the_api() -> None:
    files = list((ROOT / "agents").rglob("*.py"))
    assert ROOT / "agents" / "work.py" in files
    for file in files:
        assert not _imports(file, "supplier_sim", "backend"), file
    for file in _code_in("backend"):
        assert not _imports(file, "agents"), file
