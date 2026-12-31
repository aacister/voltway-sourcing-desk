"""Stand-ins for the AgentCore apps that the backend sends work to."""

from collections.abc import Callable
from typing import Any

import httpx2


class AppStandIn:
    """Accepts each message, or refuses every connection when stopped."""

    def __init__(self) -> None:
        """Start with nothing received."""
        self.received: list[dict[str, Any]] = []
        self.stopped = False
        self.refused = 0
        self.on_receipt: Callable[[dict[str, Any]], object] = lambda _: None

    def take(self, url: str, json: dict[str, Any]) -> httpx2.Response:
        """Take what was sent to the app's address."""
        request = httpx2.Request("POST", url)
        if self.stopped:
            self.refused += 1
            raise httpx2.ConnectError("refused", request=request)
        self.received.append(json)
        self.on_receipt(json)
        return httpx2.Response(200, json={"accepted": True}, request=request)


class AppStandIns:
    """Both apps, each at its own port."""

    def __init__(self) -> None:
        """Start with both running."""
        self.sim = AppStandIn()
        self.agents = AppStandIn()

    def post(self, url: str, json: dict[str, Any], timeout: float) -> httpx2.Response:
        """Take the place of httpx2.post."""
        app = {8080: self.agents, 8082: self.sim}[httpx2.URL(url).port or 0]
        return app.take(url, json)
