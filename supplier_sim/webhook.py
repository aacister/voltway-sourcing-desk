"""Signs each reply and posts it to the Sourcing Desk."""

import hashlib
import hmac
import os
import time

import httpx2

from supplier_sim.conversation import Reply

LOCAL_API = "http://127.0.0.1:8000"
WEBHOOK_PATH = "/api/webhooks/supplier"
SIGNATURE_HEADER = "X-Sourcing-Signature"


def send_reply(reply: Reply) -> None:
    """Post a supplier's reply, signed."""
    body = reply.model_dump_json().encode()
    headers = {
        "Content-Type": "application/json",
        SIGNATURE_HEADER: signature(body, int(time.time())),
    }
    webhook = os.environ.get("SOURCING_API", LOCAL_API) + WEBHOOK_PATH
    httpx2.post(webhook, content=body, headers=headers).raise_for_status()


def signature(body: bytes, signed_at: int) -> str:
    """Return the signature of a body at a Unix time."""
    secret = os.environ["SUPPLIER_WEBHOOK_SECRET"].encode()
    digest = hmac.new(secret, f"{signed_at}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={signed_at},v1={digest}"
