"""The buyer agents' AgentCore app."""

from threading import Thread
from typing import Any, Literal

from bedrock_agentcore import BedrockAgentCoreApp
from pydantic import BaseModel

from agents.work import carry_on

PORT = 8080

app = BedrockAgentCoreApp()


class ResumeThread(BaseModel):
    """Asks for a negotiation's next turn."""

    operation: Literal["resume_thread"]
    negotiation_id: str


@app.entrypoint
def resume_thread(payload: dict[str, Any]) -> dict[str, bool]:
    """Accept the work, and do it on a thread of its own."""
    request = ResumeThread.model_validate(payload)
    task_id = app.add_async_task(request.operation)
    Thread(target=_work, args=(request.negotiation_id, task_id), daemon=True).start()
    return {"accepted": True}


def _work(negotiation_id: str, task_id: int) -> None:
    """Take the turn, then report the work as finished."""
    try:
        carry_on(negotiation_id)
    finally:
        app.complete_async_task(task_id)


def main() -> None:
    """Serve the app on the laptop."""
    app.run(port=PORT)
