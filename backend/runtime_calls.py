"""Sends an operation to an AgentCore app."""

from typing import Any

import httpx2

TIMEOUT_SECONDS = 5  # An app accepts the work, then does it on its own time


class Unreachable(Exception):
    """The app didn't accept the operation."""


def invoke(address: str, payload: dict[str, Any]) -> None:
    """Send one operation to the app at an address."""
    try:
        reply = httpx2.post(f"{address}/invocations", json=payload, timeout=TIMEOUT_SECONDS)
        reply.raise_for_status()
    except httpx2.HTTPError as error:
        raise Unreachable(address) from error
