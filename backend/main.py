"""The Sourcing Desk's backend app, which also serves the built dashboard."""

import os
from pathlib import Path

from fastapi import FastAPI

from backend import events, me, rfqs, suppliers, threads

BUILT_DASHBOARD = Path(__file__).parent.parent / "dashboard" / "dist"

app = FastAPI(title="Voltway Sourcing Desk", docs_url=None, redoc_url=None, openapi_url=None)
for module in (me, events, rfqs, suppliers, threads):
    app.include_router(module.router, prefix="/api")
# Without a build, as in development and the tests, only the API is served
app.frontend("/", directory=os.environ.get("DASHBOARD_DIST", BUILT_DASHBOARD), check_dir=False)
