"""The real backend, with a stand-in for the judge's model at the network's edge."""

from backend.main import app
from e2e.open_router import stand_in

__all__ = ["app"]

stand_in("judge")
