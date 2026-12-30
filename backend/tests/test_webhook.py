"""Tests of checking signatures."""

import hashlib
import hmac
from datetime import UTC, datetime

import pytest

from backend.webhook import is_signed

# A worked example. The Supplier Sim's tests make the same signature, as the two share no code.
BODY = b'{"thread_id":1}'
SIGNED_AT = 1800000000
SIGNATURE = "t=1800000000,v1=2f5c736c9950fa7a73acac82c5caa8f3fd11bea83e4a4466e4aa6146b2c6c654"


@pytest.fixture(autouse=True)
def _at_the_time_of_signing(monkeypatch: pytest.MonkeyPatch) -> None:
    signed_at = datetime.fromtimestamp(SIGNED_AT, UTC)
    monkeypatch.setattr("backend.webhook.now", lambda: signed_at)


def test_the_worked_signature_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPPLIER_WEBHOOK_SECRET", "worked-example")
    assert is_signed(BODY, SIGNATURE)
    assert not is_signed(BODY, SIGNATURE.replace("t=18", "t=17"))


def test_a_blank_secret_accepts_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPPLIER_WEBHOOK_SECRET", "")
    digest = hmac.new(b"", f"{SIGNED_AT}.".encode() + BODY, hashlib.sha256).hexdigest()
    assert not is_signed(BODY, f"t={SIGNED_AT},v1={digest}")
