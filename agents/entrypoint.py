"""The buyer agents' AgentCore app."""

from threading import Thread
from typing import Annotated, Any, Literal

from bedrock_agentcore import BedrockAgentCoreApp
from pydantic import BaseModel, Field, TypeAdapter

from agents.event_work import carry_on_event
from agents.review_work import carry_on_review
from agents.work import carry_on

PORT = 8080

app = BedrockAgentCoreApp()


class ResumeEvent(BaseModel):
    """Asks for the agents' next turn on a whole event."""

    operation: Literal["resume_event"]
    run_id: str


class ResumeThread(BaseModel):
    """Asks for a negotiation's next turn."""

    operation: Literal["resume_thread"]
    negotiation_id: str


class ResumeReview(BaseModel):
    """Asks for the review of an award to go on."""

    operation: Literal["resume_review"]
    review_id: str


Request = ResumeEvent | ResumeThread | ResumeReview
REQUEST = TypeAdapter[Request](Annotated[Request, Field(discriminator="operation")])


@app.entrypoint
def accept(payload: dict[str, Any]) -> dict[str, bool]:
    """Accept the work, and do it on a thread of its own."""
    request = REQUEST.validate_python(payload)
    task_id = app.add_async_task(request.operation)
    Thread(target=_work, args=(request, task_id), daemon=True).start()
    return {"accepted": True}


def _work(request: Request, task_id: int) -> None:
    """Take the turn, then report the work as finished."""
    try:
        match request:
            case ResumeEvent():
                carry_on_event(request.run_id)
            case ResumeThread():
                carry_on(request.negotiation_id)
            case ResumeReview():
                carry_on_review(request.review_id)
    finally:
        app.complete_async_task(task_id)


def main() -> None:
    """Serve the app on the laptop."""
    app.run(port=PORT)
