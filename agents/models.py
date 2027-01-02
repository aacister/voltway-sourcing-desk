"""The models the agents use, all through OpenRouter."""

import os
from decimal import Decimal
from enum import StrEnum
from typing import NamedTuple

from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from openrouter import OPENROUTER, ModelCall, version_of

TIMEOUT_SECONDS = 120
TRIES = 3
MAX_ANSWER_TOKENS = 16_000  # Reasoning included. OpenRouter sets aside the cost of this many


class Role(StrEnum):
    """An agent that asks a model."""

    PLANNER = "planner"
    SCOUT = "scout"
    NEGOTIATOR = "negotiator"
    ANALYST = "analyst"
    COST = "cost"
    SUPPLIER_RISK = "supplier_risk"
    POLICY = "policy"


class Choice(NamedTuple):
    """A model, and how hard it is to think. None leaves that to the model."""

    model: str
    effort: str | None


CHOICES = {
    Role.PLANNER: Choice("meta/muse-ember-1.1", None),
    Role.SCOUT: Choice("meta/muse-ember-1.1", None),
    Role.ANALYST: Choice("meta/muse-ember-1.1", None),
    Role.COST: Choice("meta/muse-ember-1.1", None),
    Role.SUPPLIER_RISK: Choice("meta/muse-ember-1.1", None),
    Role.POLICY: Choice("meta/muse-ember-1.1", None),
    Role.NEGOTIATOR: Choice("openai/gpt-6-luna", "high"),
}


def model_for(role: Role) -> ChatOpenAI:
    """Return a role's model, or the one that MODEL_NAME sets for every role."""
    choice = CHOICES[role]
    return ChatOpenAI(
        model=os.environ.get("MODEL_NAME") or choice.model,
        reasoning_effort=choice.effort,
        base_url=OPENROUTER,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        use_responses_api=False,
        max_completion_tokens=MAX_ANSWER_TOKENS,
        timeout=TIMEOUT_SECONDS,
        max_retries=TRIES - 1,
    )


def model_call(answer: AIMessage, instructions: str) -> ModelCall:
    """Return what OpenRouter says an answer used."""
    used = answer.response_metadata["token_usage"]
    return ModelCall(
        id=answer.response_metadata["id"],
        model=answer.response_metadata["model_name"],
        instructions_version=version_of(instructions),
        input_tokens=used["prompt_tokens"],
        output_tokens=used["completion_tokens"],
        cost_usd=Decimal(str(used["cost"])),
    )
