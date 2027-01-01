"""Reads data governance's files in context/, for seeding. Every section starts at a ### heading."""

import re
from pathlib import Path
from typing import Any

CONTEXT = Path(__file__).parent.parent / "context"
SOURCES = ("procurement_policy", "spec_library")  # The files that agents are given sections of

# Rows of a specification that have a column of their own, or that an RFQ has no use for
NOT_SPECS = {
    "Product code",
    "Category",
    "Unit",
    "Use",
    "Chargeable weight",
    "Certifications",
    "Item",
    "---",
}

Row = dict[str, Any]


def read_sections() -> list[Row]:
    """Return each section of the files, with the id to cite it by."""
    return [section for source in SOURCES for section in _sections_in(source)]


def read_products() -> list[Row]:
    """Return the products in the spec library."""
    return [_product(section) for section in _sections_in("spec_library")]


def _sections_in(source: str) -> list[Row]:
    """Return a file's sections. A higher heading ends the section before it."""
    text = (CONTEXT / f"{source}.md").read_text(encoding="utf-8")
    found = re.findall(r"^### (\S+) (.+?)\n(.*?)(?=^#{1,3} |\Z)", text, re.MULTILINE | re.DOTALL)
    return [
        {"id": id_, "source": source, "title": title, "text": body.strip()}
        for id_, title, body in found
    ]


def _product(section: Row) -> Row:
    """Return the product that a specification describes."""
    rows = dict(re.findall(r"^\| (.+?) \| (.+?) \|$", section["text"], re.MULTILINE))
    always_required = rows["Certifications"].split(";")[0]
    return {
        "code": rows["Product code"].strip("`"),
        "spec_id": section["id"],
        "name": section["title"],
        "category": rows["Category"].lower().replace(" ", "_"),
        "specs": {item: value for item, value in rows.items() if item not in NOT_SPECS},
        "certifications": always_required.split(", "),
        "chargeable_weight_kg": rows["Chargeable weight"].removesuffix(" kg"),
    }
