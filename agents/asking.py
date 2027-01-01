"""Asks a model for a Structured Output, and says what the answer cost."""

import json
import logging
from typing import Annotated, Any, NamedTuple

from langchain_core.messages import AIMessage
from openai import OpenAIError
from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError

from agents.models import HOSTS, ModelCall, Role, model_call, model_for

MODEL_FAILED = "The model couldn't be reached, or gave no usable answer."

log = logging.getLogger(__name__)


class ModelFailed(Exception):
    """The model couldn't be reached, however often it was tried."""


def _recordable(text: str) -> str:
    """Refuse text that Postgres can't hold."""
    if "\0" in text:
        raise ValueError("The text holds a NUL character")
    return text


Text = Annotated[str, AfterValidator(_recordable)]


class Shape(BaseModel):
    """Part of an answer, with nothing added to it."""

    model_config = ConfigDict(extra="forbid")


class Answer[T](NamedTuple):
    """What the model decided, or None if that wasn't usable, and what the call used."""

    decided: T | None
    call: ModelCall | None


def ask[T: BaseModel](
    role: Role, instructions: str, document: dict[str, Any], kind: type[T]
) -> Answer[T]:
    """Ask a role's model to decide something, from instructions and a document of data."""
    extra = {"response_format": _answer_format(kind), "provider": HOSTS}
    model = model_for(role).bind(extra_body=extra)
    try:
        answer = model.invoke([("system", instructions), ("human", json.dumps(document))])
    except OpenAIError as error:
        log.warning("The model wasn't reached: %r", error)
        raise ModelFailed from error
    except (ValueError, AttributeError) as error:  # OpenRouter sent something else entirely
        log.warning("OpenRouter's reply was no answer: %r", error)
        return Answer(None, None)
    return Answer(_read(answer, kind), model_call(answer, instructions))


def _answer_format(kind: type[BaseModel]) -> dict[str, Any]:
    """Return the format to ask for. LangChain's own would lose the cost of an answer cut short."""
    schema = {"name": kind.__name__.lower(), "strict": True, "schema": kind.model_json_schema()}
    return {"type": "json_schema", "json_schema": schema}


def _read[T: BaseModel](answer: AIMessage, kind: type[T]) -> T | None:
    """Return what an answer decides, if it has the right shape."""
    try:
        return kind.model_validate_json(answer.text)
    except ValidationError:
        reason = answer.response_metadata["finish_reason"]
        log.warning("An answer was not a %s: %s", kind.__name__, reason)
        return None
