"""Tests of sharing a few connections between many requests."""

import asyncio

import httpx2
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.sign_in import signed_in

REQUESTS = 60  # More than the app has worker threads


async def _all_at_once() -> list[int]:
    """Send every request together and return their status codes."""
    transport = httpx2.ASGITransport(app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as client:
        calls = [client.get("/api/me", headers=signed_in()) for _ in range(REQUESTS)]
        return [reply.status_code for reply in await asyncio.gather(*calls)]


def test_a_burst_of_requests_shares_the_connections(client: TestClient) -> None:
    assert asyncio.run(_all_at_once()) == [200] * REQUESTS
