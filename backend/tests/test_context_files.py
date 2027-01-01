"""Tests of reading the policy and the spec library."""

from sqlalchemy import Engine, select

from backend.tables import events, products, rfqs, sections


def test_every_section_is_loaded_whole(seeded: Engine) -> None:
    query = select(sections.c.source, sections.c.id, sections.c.text)
    with seeded.connect() as connection:
        found = {(source, id_): text for source, id_, text in connection.execute(query)}
    assert sum(source == "procurement_policy" for source, _ in found) == 27
    assert sum(source == "spec_library" for source, _ in found) == 10
    limits = found["procurement_policy", "POL-1.3"]
    assert limits.startswith("A category manager may approve")
    assert limits.endswith("to stay under a limit.")


def test_a_product_has_what_an_rfq_needs(seeded: Engine) -> None:
    query = select(products).where(products.c.code == "cell-21700")
    with seeded.connect() as connection:
        cell = connection.execute(query).mappings().one()
    assert (cell["spec_id"], cell["category"]) == ("SPEC-01", "battery_cells")
    assert cell["certifications"] == ["UN 38.3"]
    assert cell["specs"] == {
        "Format": "21700 lithium-ion",
        "Capacity": "5,000 mAh",
        "Maximum continuous discharge": "15 A",
        "Minimum cycle life": "800 cycles",
    }


def test_the_products_agree_with_the_events(seeded: Engine) -> None:
    query = (
        select(events.c.category, events.c.chargeable_weight_kg, products)
        .join(rfqs, rfqs.c.event_id == events.c.id)
        .join(products, products.c.code == rfqs.c.product)
    )
    with seeded.connect() as connection:
        rows = connection.execute(query).all()
    assert len(rows) == 6
    assert all(row.category == row.category_1 for row in rows)
    assert all(row.chargeable_weight_kg == row.chargeable_weight_kg_1 for row in rows)
