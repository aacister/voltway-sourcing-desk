"""The real buyer agents, with a stand-in for the model at the network's edge."""

import httpx2

from agents.entrypoint import app
from agents.models import OPENROUTER
from agents.tests.open_router import OpenRouterStandIn, steady_buyer

__all__ = ["app"]

model = OpenRouterStandIn()
model.answer = steady_buyer
_send = httpx2.HTTPTransport.handle_request


def _send_or_stand_in(self: httpx2.HTTPTransport, request: httpx2.Request) -> httpx2.Response:
    """Answer for OpenRouter, and send anything else on its way."""
    if str(request.url).startswith(OPENROUTER):
        return model.handle(request)
    return _send(self, request)


httpx2.HTTPTransport.handle_request = _send_or_stand_in
