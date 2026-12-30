"""The Supplier Sim's AgentCore app."""

from threading import Thread
from typing import Any

from bedrock_agentcore import BedrockAgentCoreApp

from supplier_sim.conversation import DeliverMessage, Reply
from supplier_sim.scripted import opening_reply
from supplier_sim.webhook import send_reply

PORT = 8082

app = BedrockAgentCoreApp()


@app.entrypoint
def deliver_message(payload: dict[str, Any]) -> dict[str, bool]:
    """Accept a message to a supplier, and send the reply on a thread of its own."""
    message = DeliverMessage.model_validate(payload)
    reply = opening_reply(message)
    task_id = app.add_async_task(message.operation)
    Thread(target=_send, args=(reply, task_id)).start()
    return {"accepted": True}


def _send(reply: Reply, task_id: int) -> None:
    """Send the supplier's reply, then report the work as finished."""
    try:
        send_reply(reply)
    finally:
        app.complete_async_task(task_id)


def main() -> None:
    """Serve the app on the laptop."""
    app.run(port=PORT)
