"""Tests of checking a text's figures against what its writer was given."""

import pytest

from backend.figures import figures_not_in, sections_in

GIVEN = (
    '{"total": "1016309.67", "rank": 1, "duty": "28.40", "from": "2026-01-01", "days": 45, '
    '"id": "POL-6.4", "certified": "UN 38.3"}'
)


@pytest.mark.parametrize(
    "text",
    [
        "It costs $1,016,309.67 in total.",
        "Duty is 28.4%, or 28.40%.",
        "Net 45, since 2026-01-01.",
        "It ranks 1, as POL-6.1 and SPEC-07 say.",
        "No figures at all.",
        "Certified to UN-38.3.",
    ],
)
def test_a_figure_may_be_written_in_any_exact_way(text: str) -> None:
    assert figures_not_in(text, GIVEN) == []


@pytest.mark.parametrize(
    ("text", "invented"),
    [
        ("It costs $1,016,310.", ["1,016,310"]),
        ("It costs about $1.02 million.", ["1.02 million"]),
        ("It costs over $1 million.", ["1 million"]),
        ("It saves $1M.", ["1M"]),
        ("That is 1 mn, or 1 bn.", ["1 mn", "1 bn"]),
        ("It costs over one million dollars.", ["million"]),
        ("It costs 6.4% more, as POL-6.4 says.", ["6.4"]),
        ("Duty is 28%, for 45k units.", ["28", "45k"]),
    ],
)
def test_a_rounded_or_invented_figure_is_found(text: str, invented: list[str]) -> None:
    assert figures_not_in(text, GIVEN) == invented


def test_the_sections_a_text_names_are_found() -> None:
    assert sections_in("See POL-6.2 and SPEC-01, for UN-38.3.") == {"POL-6.2", "SPEC-01"}
