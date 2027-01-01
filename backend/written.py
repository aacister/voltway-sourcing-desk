"""What people write."""

from typing import Annotated

from pydantic import BaseModel, StringConstraints

Written = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class Reason(BaseModel):
    """Why a person does something."""

    reason: Written
