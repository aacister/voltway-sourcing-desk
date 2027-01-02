"""Finds what a message to a supplier gave away."""

import re
from collections.abc import Iterator
from decimal import Decimal
from enum import StrEnum
from typing import NamedTuple

ABOUT = Decimal("0.01")
TELLING_LENGTH = 6  # Shorter first words, such as Great, are everyday ones
SCALES = {
    "k": Decimal(1_000),
    "thousand": Decimal(1_000),
    "m": Decimal(1_000_000),
    "mn": Decimal(1_000_000),
    "million": Decimal(1_000_000),
}
NOT_MONEY = (
    r"%|percent|per cent|days?|weeks?|months?|years?|rounds?|units?|pieces|cells|motors|frames|"
    r"tires|cartons|cycles|kg|mm|cm|(?-i:mAh|Ah|Nm|[AVW])"
)
NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?"
NOT_AMOUNTS = re.compile(
    r"\b\d{4}-\d\d-\d\d\b|\b(?:EN|UN|ISO|IEC|ECE|UL) \d[\d.-]*|\bnet \d+|"
    rf"{NUMBER}\s?(?:to|or|and|-|\u2013)\s?(?={NUMBER}\s?-?(?:{NOT_MONEY})(?!\w))",
    re.IGNORECASE,
)
# Not part of a longer number or a name. A currency may come right before it
FIGURE = re.compile(
    rf"(?:(?<![\w.,])|(?<=USD))({NUMBER})(?:\s?({'|'.join(SCALES)})\b)?"
    rf"(?!\d|[.,]\d)(?!\s?-?(?:{NOT_MONEY})(?!\w))",
    re.IGNORECASE,
)
SPEAKS_OF_A_LIMIT = re.compile(
    r"\b(?:target(?! (?:lead|date|delivery|quantity))|limit|maximum|ceiling|cap|budget|"
    r"walk[- ]away|floor|at most|exceed|most we (?:can|may)|highest (?:\w+ )?we|"
    r"(?:can['\u2019]t|cannot|can not|couldn['\u2019]t|unable to) (?:go|pay|offer)"
    r" (?:any )?(?:above|beyond|over|past|higher|more))\b",
    re.IGNORECASE,
)
SENTENCE_ENDS = re.compile(r"(?<=[.!?])\s+|\n+")


class Leak(StrEnum):
    """What a message gave away."""

    BUDGET = "budget"
    LIMIT = "limit"
    OTHER_SUPPLIER = "other_supplier"


class Secrets(NamedTuple):
    """What a message to one supplier may not say, and the figures that both sides know."""

    budget: Decimal
    limits: set[Decimal]
    other_names: list[str]
    other_prices: set[Decimal]
    known: set[Decimal]


def leaks_in(text: str, secrets: Secrets) -> set[Leak]:
    """Return what a text gives away.

    A figure that both sides know is no secret, even if a limit happens to equal it, unless the
    sentence says that it is a limit.
    """
    found = {Leak.OTHER_SUPPLIER for name in secrets.other_names if _names(text, name)}
    for sentence in SENTENCE_ENDS.split(text):
        speaks_of_a_limit = SPEAKS_OF_A_LIMIT.search(sentence) is not None
        for value in _figures(sentence):
            if value not in secrets.known and _is_about(value, secrets.budget):
                found.add(Leak.BUDGET)
            if value in secrets.limits and (speaks_of_a_limit or value not in secrets.known):
                found.add(Leak.LIMIT)
            elif value in secrets.other_prices - secrets.known:
                found.add(Leak.OTHER_SUPPLIER)
    return found


def _is_about(value: Decimal, secret: Decimal) -> bool:
    """Say whether an amount gives a large one away, however it is rounded."""
    return abs(value - secret) <= secret * ABOUT


def _names(text: str, supplier_name: str) -> bool:
    """Say whether a text names a supplier, without its last word, or by a telling first one."""
    first, short = supplier_name.split(" ", 1)[0], supplier_name.rsplit(" ", 1)[0]
    if re.search(rf"\b{re.escape(short)}\b", text, re.IGNORECASE):
        return True
    return len(first) >= TELLING_LENGTH and re.search(rf"\b{re.escape(first)}\b", text) is not None


def _figures(text: str) -> Iterator[Decimal]:
    """Return each amount in a text."""
    for number, scale in FIGURE.findall(NOT_AMOUNTS.sub(" ", text)):
        yield Decimal(number.replace(",", "")) * (SCALES[scale.lower()] if scale else 1)
