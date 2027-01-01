"""Puts a stand-in in OpenRouter's place, for every model call a program makes."""

import httpx2

from agents.tests.open_router import OpenRouterStandIn, steady_team
from openrouter import OPENROUTER


def stand_in(name: str) -> None:
    """Answer for OpenRouter from here on. The name keeps two programs' call ids apart."""
    model = OpenRouterStandIn(name)
    model.answer = steady_team
    send = httpx2.HTTPTransport.handle_request

    def send_or_stand_in(self: httpx2.HTTPTransport, request: httpx2.Request) -> httpx2.Response:
        if str(request.url).startswith(OPENROUTER):
            return model.handle(request)
        return send(self, request)

    httpx2.HTTPTransport.handle_request = send_or_stand_in
