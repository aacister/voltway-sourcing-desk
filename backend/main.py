"""The Sourcing Desk's backend app, which also serves the built dashboard."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from backend import (
    agent_api,
    agent_event_api,
    agent_review_api,
    awards,
    evaluations,
    events,
    grading,
    me,
    negotiations,
    planning,
    replies,
    reviews,
    rfqs,
    suppliers,
    threads,
)
from backend.dependencies import get_engine
from backend.heartbeat import beating

BUILT_DASHBOARD = Path(__file__).parent.parent / "dashboard" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Keep events moving for as long as the app runs."""
    with beating(get_engine()):
        yield


app = FastAPI(
    title="Voltway Sourcing Desk",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
ROUTERS = (
    me,
    events,
    planning,
    rfqs,
    suppliers,
    threads,
    replies,
    negotiations,
    awards,
    reviews,
    evaluations,
    grading,
    agent_api,
    agent_event_api,
    agent_review_api,
)
for module in ROUTERS:
    app.include_router(module.router, prefix="/api")
# Without a build, as in development and the tests, only the API is served
app.frontend("/", directory=os.environ.get("DASHBOARD_DIST", BUILT_DASHBOARD), check_dir=False)
