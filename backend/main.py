"""The Sourcing Desk's backend app."""

from fastapi import FastAPI

from backend import events, me, rfqs, suppliers

app = FastAPI(title="Voltway Sourcing Desk", docs_url=None, redoc_url=None, openapi_url=None)
for module in (me, events, rfqs, suppliers):
    app.include_router(module.router, prefix="/api")
