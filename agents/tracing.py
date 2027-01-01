"""Traces the agents' work in Langfuse, in one session for each event."""

import os

from langchain_core.runnables import RunnableConfig
from langfuse.langchain import CallbackHandler


def traced(event_id: str, name: str, may_trace: bool) -> RunnableConfig:
    """Return the settings that trace a run, or none if it may not be or Langfuse isn't set up."""
    if not may_trace or not os.environ.get("LANGFUSE_PUBLIC_KEY"):
        return {}
    return {
        "callbacks": [CallbackHandler()],
        "metadata": {"langfuse_session_id": event_id},
        "run_name": name,
    }
