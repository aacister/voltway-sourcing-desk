"""Checks that a request comes from Voltway's own agents."""

import os
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader


def check_agent_key(key: Annotated[str, Depends(APIKeyHeader(name="X-API-Key"))]) -> None:
    """Refuse a request without the agents' key."""
    expected = os.environ["SOURCING_API_KEY"]
    # With a blank key, anyone could be an agent
    if not expected or not secrets.compare_digest(key.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The agents' key is not valid.")


NEEDS_AGENT_KEY = Depends(check_agent_key)
