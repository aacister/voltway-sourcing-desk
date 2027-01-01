"""Tests of what the scorer may read of a supplier."""

from pathlib import Path

import pytest

from supplier_sim import limits
from supplier_sim.limits import limits_of, suppliers_version
from supplier_sim.personas import persona


def test_a_supplier_s_limits_are_its_own() -> None:
    hidden = limits_of("kestrel-cells", "cell-21700")
    assert hidden.lowest_unit_price == persona("kestrel-cells").reservation_prices_usd["cell-21700"]


def test_the_version_changes_with_the_suppliers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    before = suppliers_version()
    assert suppliers_version() == before
    changed = tmp_path / "data.json"
    changed.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(limits, "FILE", changed)
    assert suppliers_version() != before
