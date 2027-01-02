"""The real buyer agents, with a stand-in for the model at the network's edge."""

from agents.entrypoint import app
from e2e.open_router import stand_in

__all__ = ["app"]

stand_in("agents")
