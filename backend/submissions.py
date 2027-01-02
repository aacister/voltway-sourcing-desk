"""The work that the agents submit on a whole event, each piece recorded and acted on once."""

from fastapi import HTTPException, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Connection, insert, select

from backend.clock import now
from backend.event_steps import AGENTS_STEPS
from backend.model_calls import Role
from backend.refusal import Refusal
from backend.tables import events, submissions


class Attempt(BaseModel):
    """Which try, in which of the agents' turns, a piece of work is."""

    turn: int
    attempt: int


class Earlier(BaseModel):
    """What came of work that was submitted before."""

    refusal: str | None


def earlier_result(connection: Connection, event_id: str, tried: Attempt) -> Earlier | None:
    """Return what came of the same attempt before. Refuse a new one that is out of turn."""
    same = (submissions.c.turn == tried.turn, submissions.c.attempt == tried.attempt)
    query = select(submissions.c.refusal).where(submissions.c.event_id == event_id, *same)
    found = connection.execute(query).one_or_none()
    if found:
        return Earlier(refusal=found.refusal)
    its_turn = select(events.c.id).where(
        events.c.id == event_id,
        events.c.turn == tried.turn,
        events.c.status.in_(AGENTS_STEPS),
        events.c.is_stopped.is_(False),
    )
    if connection.execute(its_turn).first() is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "It isn't the agents' turn.")
    return None


def record_submission(
    connection: Connection,
    event_id: str,
    tried: Attempt,
    role: Role,
    work: BaseModel,
    broken: list[Refusal],
) -> str | None:
    """Record a piece of work, and return the refusal if it breaks any rule."""
    refusal = " ".join(map(str, broken)) or None
    connection.execute(
        insert(submissions).values(
            event_id=event_id,
            role=role,
            work=work.model_dump(mode="json"),
            refusal=refusal,
            submitted_at=now(),
            **tried.model_dump(include=set(Attempt.model_fields)),
        )
    )
    return refusal


def answer_to_try(refusal: str | None) -> Response:
    """Return the answer to a submission. Raising a refusal would undo the record of it."""
    if refusal:
        return JSONResponse({"detail": refusal}, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
