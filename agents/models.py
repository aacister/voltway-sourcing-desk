"""The models the agents use, all through OpenRouter."""

import os
from decimal import Decimal

from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, SecretStr

OPENROUTER = "https://openrouter.ai/api/v1"
NEGOTIATOR = "openai/gpt-6-luna"
TIMEOUT_SECONDS = 120
TRIES = 3
MAX_ANSWER_TOKENS = 16_000  # Reasoning included. OpenRouter sets aside the cost of this many


class ModelCall(BaseModel):
    """What one call to a model used."""

    id: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal


def negotiator_model() -> ChatOpenAI:
    """Return the negotiator's model, or the one that MODEL_NAME sets for every role."""
    return ChatOpenAI(
        model=os.environ.get("MODEL_NAME") or NEGOTIATOR,
        reasoning_effort="high",
        base_url=OPENROUTER,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        use_responses_api=False,
        max_completion_tokens=MAX_ANSWER_TOKENS,
        timeout=TIMEOUT_SECONDS,
        max_retries=TRIES - 1,
    )


def model_call(answer: AIMessage) -> ModelCall:
    """Return what OpenRouter says an answer used."""
    used = answer.response_metadata["token_usage"]
    return ModelCall(
        id=answer.response_metadata["id"],
        model=answer.response_metadata["model_name"],
        input_tokens=used["prompt_tokens"],
        output_tokens=used["completion_tokens"],
        cost_usd=Decimal(str(used["cost"])),
    )
