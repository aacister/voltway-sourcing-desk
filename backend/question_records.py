"""What the planner asked the category manager, and the answers."""

from pydantic import BaseModel
from sqlalchemy import Connection, select

from backend.tables import questions


class Question(BaseModel):
    """A question, with its answer once there is one."""

    id: int
    question: str
    answer: str | None


def questions_of(connection: Connection, event_id: str) -> list[Question]:
    """Return the questions asked about an event, oldest first."""
    query = select(questions).where(questions.c.event_id == event_id).order_by(questions.c.id)
    return [Question.model_validate(row) for row in connection.execute(query).mappings()]
