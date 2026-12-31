"""The agents' one connection to the Sourcing Desk's backend."""

import os
from functools import cache

import httpx2

LOCAL_API = "http://127.0.0.1:8000"
TIMEOUT_SECONDS = 15


@cache
def client() -> httpx2.Client:
    """Return the client that every request goes through, with the agents' key."""
    return httpx2.Client(
        base_url=os.environ.get("SOURCING_API", LOCAL_API),
        headers={"X-API-Key": os.environ["SOURCING_API_KEY"]},
        timeout=TIMEOUT_SECONDS,
    )
