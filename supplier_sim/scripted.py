"""Replies in fixed text, with no model."""

from supplier_sim.conversation import DeliverMessage, Reply
from supplier_sim.replies import Words, compose
from supplier_sim.stance import Stance

THANKS = {
    Stance.QUOTING: "Thank you for your request.",
    Stance.LEAVING: "Thank you for your interest.",
}


def reply_to(message: DeliverMessage) -> Reply:
    """Answer a message in fixed text."""
    return compose(message, lambda _, stance, __: Words(fixed_words(stance), []))


def fixed_words(stance: Stance) -> str:
    """Return the words that open a reply."""
    return THANKS.get(stance, "Thank you for your offer.")
