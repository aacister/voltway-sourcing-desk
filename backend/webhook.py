"""Checks that a reply really comes from the Supplier Sim."""

import hashlib
import hmac
import os
import re

from backend.clock import now

SIGNATURE_HEADER = "X-Sourcing-Signature"
MAX_AGE_SECONDS = 300


def is_signed(body: bytes, signature: str) -> bool:
    """Return whether the signature is recent and made for this body with our secret."""
    secret = os.environ["SUPPLIER_WEBHOOK_SECRET"]
    parts = re.fullmatch(r"t=([0-9]{1,12}),v1=([0-9a-f]{64})", signature)
    if not secret or not parts:  # With a blank secret, anyone could sign
        return False
    signed_at, digest = parts.groups()
    expected = hmac.new(secret.encode(), f"{signed_at}.".encode() + body, hashlib.sha256)
    is_recent = abs(now().timestamp() - int(signed_at)) <= MAX_AGE_SECONDS
    return hmac.compare_digest(expected.hexdigest(), digest) and is_recent
