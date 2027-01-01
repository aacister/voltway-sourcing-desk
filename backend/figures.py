"""Checks that a text holds only figures and policy sections that its writer was given.

It can't tell whether a figure that was given is used for the right thing.
"""

import re
from decimal import Decimal

SECTION = re.compile(r"\b(?:POL|PB|CL|SPEC)-\d+(?:\.\d+)?\b")
# A figure given as 1,016,309.67 may not become "1.02 million", or "$1M" beside a rank of 1
FIGURE = re.compile(
    r"(\d+(?:,\d{3})*(?:\.\d+)?)(\s?(?:[kmb]|mn|bn|thousand|million|billion)\b)?"
    r"|\b(hundred|thousand|million|billion)s?\b",
    re.IGNORECASE,
)


def sections_in(text: str) -> set[str]:
    """Return the ids of the sections that a text names."""
    return set(SECTION.findall(text))


def figures_not_in(text: str, given: str) -> list[str]:
    """Return the figures in a text that are nowhere in what was given, however they are written."""
    known = {_value(number) for number, _, _ in _figures(given) if number}
    return [
        number + scale + word
        for number, scale, word in _figures(text)
        if scale or word or _value(number) not in known
    ]


def _figures(text: str) -> list[tuple[str, str, str]]:
    """Return each number with any scale after it, or an amount in words. Section ids aren't any."""
    return FIGURE.findall(SECTION.sub(" ", text))


def _value(number: str) -> Decimal:
    """Return the value of a number such as 1,250.00."""
    return Decimal(number.replace(",", ""))
