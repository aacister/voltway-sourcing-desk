"""The Supplier Sim's hidden limits stay out of reach of the buyer's code."""

from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
SOURCES = {".py", ".ts", ".tsx"}


def test_nothing_reads_the_personas_or_imports_the_sim() -> None:
    files = [
        file
        for folder in ("backend", "dashboard/src", "e2e")
        for file in (ROOT / folder).rglob("*")
        if file.suffix in SOURCES and "tests" not in file.parts
    ]
    assert ROOT / "backend" / "supplier_service.py" in files
    for file in files:
        text = file.read_text(encoding="utf-8")
        assert "personas" not in text and "supplier_sim" not in text, file
