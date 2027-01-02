"""The Supplier Sim's AgentCore app."""

import os
from threading import Lock, Thread
from typing import Any

from bedrock_agentcore import BedrockAgentCoreApp

from supplier_sim import persona, scripted
from supplier_sim.conversation import DeliverMessage
from supplier_sim.profiles import profile
from supplier_sim.webhook import send_reply

PORT = 8082

app = BedrockAgentCoreApp()
_lock = Lock()
_answering: set[tuple[int, int]] = set()  # Each thread and round that a reply is being written for


@app.entrypoint
def deliver_message(payload: dict[str, Any]) -> dict[str, bool]:
    """Accept a message to a supplier, and answer it on a thread of its own.

    A message that comes again while its answer is being written is the same one.
    """
    message = DeliverMessage.model_validate(payload)
    profile(message.supplier_id)  # Refuses a supplier that it can't play
    key = (message.thread_id, message.round)
    with _lock:
        if key in _answering:
            return {"accepted": True}
        _answering.add(key)
    task_id = app.add_async_task(message.operation)
    Thread(target=_answer, args=(message, key, task_id)).start()
    return {"accepted": True}


def _answer(message: DeliverMessage, key: tuple[int, int], task_id: int) -> None:
    """Send the supplier's reply, then report the work as finished."""
    is_scripted = os.environ.get("SIM_MODE") == "scripted"
    try:
        send_reply((scripted if is_scripted else persona).reply_to(message))
    finally:
        with _lock:
            _answering.remove(key)
        app.complete_async_task(task_id)


def main() -> None:
    """Serve the app on the laptop."""
    app.run(port=PORT)
