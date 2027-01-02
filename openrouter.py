"""The way to every model. Shared by the three parts that ask one: agents, suppliers and judge."""

import json
import logging
import os
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Any, NamedTuple

import httpx2
from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError

OPENROUTER = "https://openrouter.ai/api/v1"
# Google's host fills a Structured Output with "test" or "placeholder", 8 times out of 8 when tried
HOSTS = {"ignore": ["google-vertex"]}

# The model was asked, but its answer never came through. It may have cost money all the same
ANSWER_LOST = (httpx2.ReadTimeout, httpx2.ReadError, httpx2.RemoteProtocolError)

log = logging.getLogger(__name__)


class ModelFailed(Exception):
    """The model couldn't be reached."""


def _recordable(text: str) -> str:
    """Refuse text that Postgres can't hold."""
    if "\0" in text:
        raise ValueError("The text holds a NUL character")
    return text


Text = Annotated[str, AfterValidator(_recordable)]


class Shape(BaseModel):
    """Part of an answer, with nothing added to it."""

    model_config = ConfigDict(extra="forbid")


class ModelCall(BaseModel):
    """What one call to a model used."""

    id: str
    model: str
    instructions_version: str  # A short hash of their text, so that no change goes unnoticed
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal


class Answer[T](NamedTuple):
    """What the model decided, or None if that wasn't usable, and what the call used, if known."""

    decided: T | None
    call: ModelCall | None


class Model(NamedTuple):
    """A model, how hard it is to think, and how much and how long it may."""

    name: str
    effort: str
    max_tokens: int  # Reasoning included
    timeout_seconds: int


class _Usage(BaseModel):
    """What OpenRouter says an answer used."""

    prompt_tokens: int
    completion_tokens: int
    cost: Decimal


class _Message(BaseModel):
    """The answer itself, which a model that was cut short leaves out."""

    content: str | None = None


class _Choice(BaseModel):
    """The one answer we ask for."""

    message: _Message


class _Completion(BaseModel):
    """OpenRouter's reply."""

    id: str
    model: str
    choices: Annotated[list[_Choice], AfterValidator(lambda choices: choices[:1])]
    usage: _Usage


def ask[T: BaseModel](
    model: Model, instructions: str, document: dict[str, Any], kind: type[T]
) -> Answer[T]:
    """Ask a model once to decide something, from instructions and a document of data."""
    body = {
        "model": model.name,
        "reasoning": {"effort": model.effort},
        "max_tokens": model.max_tokens,
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": json.dumps(document)},
        ],
        "response_format": answer_format(kind),
        "provider": HOSTS | {"require_parameters": True},
    }
    headers = {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}
    try:
        with httpx2.Client(headers=headers, timeout=model.timeout_seconds) as client:
            reply = client.post(f"{OPENROUTER}/chat/completions", json=body).raise_for_status()
    except ANSWER_LOST as error:
        log.warning("The model's answer was lost: %r", error)
        return Answer(None, None)
    except httpx2.HTTPError as error:
        log.warning("The model wasn't reached: %r", error)
        raise ModelFailed from error
    try:
        completion = _Completion.model_validate_json(reply.content)
    except ValidationError:
        log.warning("OpenRouter's reply was no answer")
        return Answer(None, None)
    call = ModelCall(
        id=completion.id,
        model=completion.model,
        instructions_version=version_of(instructions),
        input_tokens=completion.usage.prompt_tokens,
        output_tokens=completion.usage.completion_tokens,
        cost_usd=completion.usage.cost,
    )
    return Answer(_read(completion, kind), call)


def answer_format(kind: type[BaseModel]) -> dict[str, Any]:
    """Return the format to ask for, as a strict Structured Output."""
    schema = {"name": kind.__name__.lower(), "strict": True, "schema": kind.model_json_schema()}
    return {"type": "json_schema", "json_schema": schema}


def version_of(instructions: str) -> str:
    """Return a short hash of some instructions."""
    return sha256(instructions.encode()).hexdigest()[:12]


def _read[T: BaseModel](completion: _Completion, kind: type[T]) -> T | None:
    """Return what an answer decides, if it has the right shape."""
    try:
        return kind.model_validate_json(completion.choices[0].message.content or "")
    except (ValidationError, IndexError):
        log.warning("An answer was not a %s", kind.__name__)
        return None
