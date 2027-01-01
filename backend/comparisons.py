"""Compares the final offers by total cost, as soon as every negotiation on an event is over."""

from dataclasses import asdict
from datetime import date

from sqlalchemy import Connection, insert, select

from backend.event_records import PlannedEvent, find_event
from backend.event_steps import give_agents_turn
from backend.market_rates import find_duty_rate, find_freight_rate
from backend.products import find_product
from backend.statuses import UNFINISHED, EventStatus, ThreadStatus
from backend.supplier_records import find_supplier
from backend.tables import cost_breakdowns, threads
from backend.tco import Costs, total_cost
from backend.thread_records import Thread


def compare_when_over(connection: Connection, event_id: str) -> None:
    """Record each final offer's total cost and hand the event to the analyst, once all are in."""
    still_on = (threads.c.event_id == event_id, threads.c.status.in_(UNFINISHED))
    if connection.execute(select(threads.c.id).where(*still_on).limit(1)).first():
        return
    event = find_event(connection, event_id, PlannedEvent)
    assert event  # Only one with an RFQ has negotiations
    give_agents_turn(connection, event_id, EventStatus.NEGOTIATING, EventStatus.ANALYZING)
    for thread in event.threads:
        if thread.status == ThreadStatus.FINAL_OFFER:
            _record_cost(connection, event, thread)


def _record_cost(connection: Connection, event: PlannedEvent, thread: Thread) -> None:
    """Work out a final offer's total cost at the latest rates, and record it with them."""
    offer = thread.messages[-1].offer
    supplier = find_supplier(connection, thread.supplier_id)
    product = find_product(connection, event.rfq.product)
    assert offer and supplier and product  # As the rules on final offers and RFQs require
    on: date = event.clock.time.date()
    freight = find_freight_rate(connection, supplier.country, on)
    duty = find_duty_rate(connection, event.category, supplier.country, on)
    costs = Costs(
        chargeable_weight_kg=product.chargeable_weight_kg,
        freight_usd_per_kg=freight.usd_per_kg,
        duty_rate_pct=duty.duty_rate_pct,
        defect_rate_pct=supplier.defect_rate_pct,
    )
    connection.execute(
        insert(cost_breakdowns).values(
            thread_id=thread.id,
            freight_effective_from=freight.effective_from,
            duty_effective_from=duty.effective_from,
            **asdict(costs),
            **asdict(total_cost(offer, costs)),
        )
    )
