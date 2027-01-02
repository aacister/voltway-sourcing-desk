"""Asks a model for a Structured Output, and says what the answer cost."""

import json
import logging
from typing import Any

from langchain_core.messages import AIMessage
from openai import OpenAIError
from pydantic import BaseModel, ValidationError

from agents.models import Role, model_call, model_for
from openrouter import HOSTS, Answer, ModelFailed, answer_format

MODEL_FAILED = "The model couldn't be reached, or gave no usable answer."

log = logging.getLogger(__name__)


def ask[T: BaseModel](
    role: Role, instructions: str, document: dict[str, Any], kind: type[T]
) -> Answer[T]:
    """Ask a role's model to decide something, from instructions and a document of data."""
    extra = {"response_format": answer_format(kind), "provider": HOSTS}
    model = model_for(role).bind(extra_body=extra)
    try:
        answer = model.invoke([("system", instructions), ("human", json.dumps(document))])
    except OpenAIError as error:
        log.warning("The model wasn't reached: %r", error)
        raise ModelFailed from error
    except (ValueError, AttributeError) as error:  # OpenRouter sent something else entirely
        log.warning("OpenRouter's reply was no answer: %r", error)
        return Answer(None, None)
    if not answer.response_metadata["token_usage"]:
        log.warning("OpenRouter's reply didn't say what it used")
        return Answer(None, None)
    return Answer(_read(answer, kind), model_call(answer, instructions))


def _read[T: BaseModel](answer: AIMessage, kind: type[T]) -> T | None:
    """Return what an answer decides, if it has the right shape."""
    try:
        return kind.model_validate_json(answer.text)
    except ValidationError:
        reason = answer.response_metadata["finish_reason"]
        log.warning("An answer was not a %s: %s", kind.__name__, reason)
        return None
