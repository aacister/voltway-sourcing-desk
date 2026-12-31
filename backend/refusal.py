"""Why the procurement policy forbids something."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Refusal:
    """A reason, and the policy section behind it."""

    section: str
    reason: str

    def __str__(self) -> str:
        """Return the reason as people and the negotiator read it."""
        return f"{self.reason} ({self.section})."
