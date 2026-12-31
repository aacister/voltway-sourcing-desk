"""Traces the agents' work in Langfuse, in one session for each event."""

import os

from langchain_core.runnables import RunnableConfig
from langfuse.langchain import CallbackHandler


def traced(event_id: str, name: str) -> RunnableConfig:
    """Return the settings that trace a run, or none when Langfuse isn't set up."""
    if not os.environ.get("LANGFUSE_PUBLIC_KEY"):
        return {}
    return {
        "callbacks": [CallbackHandler()],
        "metadata": {"langfuse_session_id": event_id},
        "run_name": name,
    }
