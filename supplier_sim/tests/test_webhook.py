"""Tests of signing replies."""

import pytest

from supplier_sim.webhook import signature


def test_the_worked_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    # A worked example. The backend's tests accept the same signature, as the two share no code.
    monkeypatch.setenv("SUPPLIER_WEBHOOK_SECRET", "worked-example")
    assert signature(b'{"thread_id":1}', 1800000000) == (
        "t=1800000000,v1=2f5c736c9950fa7a73acac82c5caa8f3fd11bea83e4a4466e4aa6146b2c6c654"
    )
