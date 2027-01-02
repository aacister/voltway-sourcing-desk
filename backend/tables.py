"""The app's tables."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Dialect,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.types import TypeEngine

from backend.database import SCHEMA, SQLITE


class Exact(TypeDecorator[Decimal]):
    """An exact decimal: numeric in Postgres, text in SQLite, which has no decimal type.

    Compare, sort and add amounts in Python, never in SQL, where SQLite would treat them as text.
    """

    impl = Numeric
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Any]:
        """Choose the column type for the database."""
        return dialect.type_descriptor(String() if dialect.name == SQLITE else Numeric())

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> Any:
        """Store the value as text in SQLite."""
        return str(value) if value is not None and dialect.name == SQLITE else value

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        """Read the value back as a Decimal."""
        return None if value is None else Decimal(value)


class UtcTime(TypeDecorator[datetime]):
    """A time in UTC. SQLite drops the time zone, so it is put back on reading."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Return the time with its time zone."""
        return value.replace(tzinfo=UTC) if value and dialect.name == SQLITE else value


metadata = MetaData(schema=SCHEMA)

users = Table(
    "users",
    metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("email", String, nullable=False, unique=True),
    Column("role", String, nullable=False),
    Column("categories", JSON, nullable=False),
    Column("approval_limit_usd", Exact),
)

suppliers = Table(
    "suppliers",
    metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("category", String, nullable=False),
    Column("city", String, nullable=False),
    Column("country", String, nullable=False),
    Column("currency", String, nullable=False),
    Column("incoterm", String, nullable=False),
    Column("certifications", JSON, nullable=False),
    Column("monthly_capacity", Integer, nullable=False),
    Column("min_order_quantity", Integer, nullable=False),
    Column("lead_time_days", Integer, nullable=False),
    Column("payment_terms_days", Integer, nullable=False),
    Column("defect_rate_pct", Exact, nullable=False),
    Column("risk_score", Integer, nullable=False),
    Column("status", String, nullable=False),
    Column("supplier_since", Integer, nullable=False),
    Column("ratings", JSON, nullable=False),
    Column("contact_email", String, nullable=False),
)

purchase_orders = Table(
    "purchase_orders",
    metadata,
    Column("id", String, primary_key=True),
    Column("supplier_id", ForeignKey(suppliers.c.id), nullable=False, index=True),
    Column("category", String, nullable=False),
    Column("product", String, nullable=False),
    Column("ordered_on", Date, nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("currency", String, nullable=False),
    Column("unit_price", Exact, nullable=False),
    Column("fx_week", Date, nullable=False),
    Column("fx_units_per_usd", Exact, nullable=False),
    Column("total_usd", Exact, nullable=False),
    Column("payment_terms_days", Integer, nullable=False),
    Column("promised_on", Date, nullable=False),
    Column("delivered_on", Date),
    Column("units_rejected", Integer),
)

# What Voltway buys, from the spec library.
products = Table(
    "products",
    metadata,
    Column("code", String, primary_key=True),
    Column("spec_id", String, nullable=False),
    Column("name", String, nullable=False),
    Column("category", String, nullable=False),
    Column("specs", JSON, nullable=False),
    Column("certifications", JSON, nullable=False),
    Column("chargeable_weight_kg", Exact, nullable=False),
)

# Each section of the policy and the spec library, by the id that agents cite.
sections = Table(
    "sections",
    metadata,
    Column("id", String, primary_key=True),
    Column("source", String, nullable=False),
    Column("title", String, nullable=False),
    Column("text", Text, nullable=False),
)

# Both to the US, where everything Voltway buys is delivered.
duty_rates = Table(
    "duty_rates",
    metadata,
    Column("category", String, primary_key=True),
    Column("origin", String, primary_key=True),
    Column("effective_from", Date, primary_key=True),
    Column("duty_rate_pct", Exact, nullable=False),
)
freight_rates = Table(
    "freight_rates",
    metadata,
    Column("origin", String, primary_key=True),
    Column("effective_from", Date, primary_key=True),
    Column("usd_per_kg", Exact, nullable=False),
    Column("transit_days", Integer, nullable=False),
)

events = Table(
    "events",
    metadata,
    Column("id", String, primary_key=True),
    Column("title", String, nullable=False),
    Column("category", String, nullable=False),
    Column("requested_by", ForeignKey(users.c.id), nullable=False),
    Column("request", Text, nullable=False),
    Column("opens_on", Date, nullable=False),
    Column("status", String, nullable=False),
    Column("run_id", String, nullable=False, unique=True),  # Of the agents' work on the event
    Column("turn", Integer, nullable=False),  # Goes up each time the agents are to work on it
    Column("is_stopped", Boolean, nullable=False),  # Until the category manager tries again
    Column("asked_at", UtcTime),  # Real time. Empty when the agents haven't heard of this turn
    # Empty until the planner has written the RFQ, or the manager sets them
    Column("budget_usd", Exact),
    Column("target_cost_per_unit_usd", Exact),
    Column("walk_away_cost_per_unit_usd", Exact),
    Column("floor_unit_price_usd", Exact),
    Column("clock_time", UtcTime, nullable=False),
    Column("clock_saved_at", UtcTime),  # Real time. Empty until the clock starts
    Column("clock_speed", Integer, nullable=False),
    # Only for an event that a person ended without an award
    Column("end_reason", Text),
    Column("ended_by", ForeignKey(users.c.id)),
    Column("ended_at", UtcTime),
)

# What suppliers are told. One for each event, so every supplier gets the same RFQ and deadline.
rfqs = Table(
    "rfqs",
    metadata,
    Column("event_id", ForeignKey(events.c.id), primary_key=True),
    Column("product", String, nullable=False),
    Column("specs", JSON, nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("required_certifications", JSON, nullable=False),
    Column("ship_to", String, nullable=False),
    Column("delivery_by", Date, nullable=False),
    Column("quote_deadline", Date, nullable=False),
    Column("payment_terms_days", Integer, nullable=False),
    Column("currency", String, nullable=False),
    Column("citations", JSON, nullable=False),  # The sections the planner worked from
    Column("few_suppliers_reason", Text),  # Why to go on with fewer than 3 suppliers (POL-3.1)
    Column("approved_by", ForeignKey(users.c.id)),
    Column("approved_at", UtcTime),
)

# What the planner asked the category manager, rather than guess.
questions = Table(
    "questions",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("event_id", ForeignKey(events.c.id), nullable=False, index=True),
    Column("question", Text, nullable=False),
    Column("answer", Text),
    Column("answered_by", ForeignKey(users.c.id)),
)

# Everything a role that works on the whole event submitted, and any refusal.
submissions = Table(
    "submissions",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("event_id", ForeignKey(events.c.id), nullable=False),
    Column("turn", Integer, nullable=False),
    Column("attempt", Integer, nullable=False),
    Column("role", String, nullable=False),
    Column("work", JSON, nullable=False),
    Column("refusal", Text),
    Column("submitted_at", UtcTime, nullable=False),  # Real time
    UniqueConstraint("event_id", "turn", "attempt"),
)

# The scout's choice among the suppliers that qualified.
shortlist_entries = Table(
    "shortlist_entries",
    metadata,
    Column("event_id", ForeignKey(events.c.id), primary_key=True),
    Column("supplier_id", ForeignKey(suppliers.c.id), primary_key=True),
    Column("is_chosen", Boolean, nullable=False),
    Column("reason", Text, nullable=False),
)

threads = Table(
    "threads",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("event_id", ForeignKey(events.c.id), nullable=False),
    Column("supplier_id", ForeignKey(suppliers.c.id), nullable=False),
    Column("status", String, nullable=False),
    Column("risk_reason", Text),
    Column("left_out_reason", Text),
    Column("left_out_by", ForeignKey(users.c.id)),
    Column("left_out_at", UtcTime),
    Column("negotiation_id", String, nullable=False, unique=True),
    Column("asked_at", UtcTime),  # Real time. Empty when the agents haven't heard of this turn
    UniqueConstraint("event_id", "supplier_id"),
)


def _offer_columns() -> list[Column[Any]]:
    """Return the columns that hold an offer."""
    return [
        Column("offer_unit_price", Exact),
        Column("offer_currency", String),
        Column("offer_quantity", Integer),
        Column("offer_incoterm", String),
        Column("offer_lead_time_days", Integer),
        Column("offer_payment_terms_days", Integer),
    ]


# A supplier's reply isn't delivered until the event's clock reaches the time it was sent.
messages = Table(
    "messages",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("thread_id", ForeignKey(threads.c.id), nullable=False, index=True),
    Column("round", Integer, nullable=False),
    Column("sender", String, nullable=False),
    Column("text", Text, nullable=False),
    Column("sent_at", UtcTime, nullable=False),
    Column("tried_at", UtcTime),  # Real time of our last try to deliver it
    Column("delivered", Boolean, nullable=False),
    *_offer_columns(),
    UniqueConstraint("thread_id", "round", "sender"),
)

# What a negotiator decided after each round's answer, and any refusal, after which it tries again.
moves = Table(
    "moves",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("thread_id", ForeignKey(threads.c.id), nullable=False),
    Column("round", Integer, nullable=False),
    Column("attempt", Integer, nullable=False),
    Column("kind", String, nullable=False),
    Column("reason", Text, nullable=False),
    Column("refusal", Text),
    Column("decided_at", UtcTime, nullable=False),
    *_offer_columns(),
    UniqueConstraint("thread_id", "round", "attempt"),
)

# Each time a negotiation, or the work on a whole event, stopped for the category manager.
stops = Table(
    "stops",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("event_id", ForeignKey(events.c.id), nullable=False, index=True),
    Column("thread_id", ForeignKey(threads.c.id), index=True),  # Only for a negotiation
    Column("reason", Text, nullable=False),
    Column("stopped_at", UtcTime, nullable=False),
)

# The specialists' review of an award, at most one for each event.
reviews = Table(
    "reviews",
    metadata,
    Column("id", String, primary_key=True),
    Column("event_id", ForeignKey(events.c.id), nullable=False, unique=True),
    Column("status", String, nullable=False),
    Column("run", Integer, nullable=False),  # Goes up each time somebody has it try again
    Column("asked_by", ForeignKey(users.c.id)),  # Empty when it started by itself
    Column("stop_reason", Text),  # Or why it ended with no shared view
    Column("asked_at", UtcTime),  # Real time. Empty when the agents haven't heard of this turn
)

# What a specialist said on its turn, and any refusal, after which it tries again.
review_turns = Table(
    "review_turns",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("review_id", ForeignKey(reviews.c.id), nullable=False),
    Column("turn", Integer, nullable=False),
    Column("run", Integer, nullable=False),
    Column("attempt", Integer, nullable=False),
    Column("specialist", String, nullable=False),
    Column("work", JSON, nullable=False),
    Column("refusal", Text),
    Column("submitted_at", UtcTime, nullable=False),  # Real time
    UniqueConstraint("review_id", "turn", "run", "attempt"),
)

model_calls = Table(
    "model_calls",
    metadata,
    Column("id", String, primary_key=True),
    Column("event_id", ForeignKey(events.c.id), nullable=False, index=True),
    Column("thread_id", ForeignKey(threads.c.id), index=True),  # Only for a negotiation
    Column("review_id", ForeignKey(reviews.c.id), index=True),  # Only for an award's review
    Column("role", String, nullable=False),
    Column("model", String, nullable=False),
    Column("instructions_version", String, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost_usd", Exact, nullable=False),
)

# The total cost of each final offer (POL-6.1), with every rate it was worked out from.
cost_breakdowns = Table(
    "cost_breakdowns",
    metadata,
    Column("thread_id", ForeignKey(threads.c.id), primary_key=True),
    Column("price", Exact, nullable=False),
    Column("freight", Exact, nullable=False),
    Column("duty", Exact, nullable=False),
    Column("quality_risk", Exact, nullable=False),
    Column("payment_credit", Exact, nullable=False),
    Column("total", Exact, nullable=False),
    Column("per_unit", Exact, nullable=False),
    Column("chargeable_weight_kg", Exact, nullable=False),
    Column("freight_usd_per_kg", Exact, nullable=False),
    Column("freight_effective_from", Date, nullable=False),
    Column("duty_rate_pct", Exact, nullable=False),
    Column("duty_effective_from", Date, nullable=False),
    Column("defect_rate_pct", Exact, nullable=False),
)

# What the analyst recommends. No supplier when there are no final offers.
recommendations = Table(
    "recommendations",
    metadata,
    Column("event_id", ForeignKey(events.c.id), primary_key=True),
    Column("supplier_id", ForeignKey(suppliers.c.id)),
    Column("explanation", Text, nullable=False),
    Column("citations", JSON, nullable=False),
)

awards = Table(
    "awards",
    metadata,
    Column("event_id", ForeignKey(events.c.id), primary_key=True),
    Column("thread_id", ForeignKey(threads.c.id), nullable=False),  # Whose final offer it takes
    Column("reason", Text),  # Only against the recommendation
    Column("sole_source_reason", Text),  # Only after negotiating with one supplier (POL-6.4)
    Column("approved_by", ForeignKey(users.c.id), nullable=False),
    Column("approved_at", UtcTime, nullable=False),
)

# Both sets that evaluations copy their events from, with the RFQ of each.
test_events = Table(
    "test_events",
    metadata,
    Column("id", String, primary_key=True),
    Column("set", String, nullable=False),
    Column("title", String, nullable=False),
    Column("category", String, nullable=False),
    Column("requested_by", ForeignKey(users.c.id), nullable=False),
    Column("request", Text, nullable=False),
    Column("opens_on", Date, nullable=False),
    Column("budget_usd", Exact, nullable=False),
    Column("target_cost_per_unit_usd", Exact, nullable=False),
    Column("walk_away_cost_per_unit_usd", Exact, nullable=False),
    Column("floor_unit_price_usd", Exact, nullable=False),
    Column("product", String, nullable=False),
    Column("specs", JSON, nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("required_certifications", JSON, nullable=False),
    Column("ship_to", String, nullable=False),
    Column("delivery_by", Date, nullable=False),
    Column("quote_deadline", Date, nullable=False),
    Column("payment_terms_days", Integer, nullable=False),
    Column("currency", String, nullable=False),
)

evaluations = Table(
    "evaluations",
    metadata,
    Column("id", String, primary_key=True),
    Column("set", String, nullable=False),
    Column("contestant", String, nullable=False),
    Column("suppliers_version", String, nullable=False),
    Column("spending_limit_usd", Exact, nullable=False),
    Column("status", String, nullable=False),
    Column("started_by", ForeignKey(users.c.id), nullable=False),
    Column("started_at", UtcTime, nullable=False),  # Real time
    Column("ended_at", UtcTime),  # Real time
)
_is_running = text("status = 'running'")
Index(
    "one_evaluation_at_a_time",
    evaluations.c.status,
    unique=True,
    postgresql_where=_is_running,
    sqlite_where=_is_running,
)

# Fixed awards to advise on: a test event with how each of its negotiations ended.
test_awards = Table(
    "test_awards",
    metadata,
    Column("id", String, primary_key=True),
    Column("kind", String, nullable=False),
    Column("test_event_id", ForeignKey(test_events.c.id), nullable=False),
    Column("source", Text, nullable=False),
    Column("outcomes", JSON, nullable=False),
)

# The events that are an evaluation's own. An event that isn't here is a real one.
evaluation_events = Table(
    "evaluation_events",
    metadata,
    Column("event_id", ForeignKey(events.c.id), primary_key=True),
    Column("evaluation_id", ForeignKey(evaluations.c.id), nullable=False),
    Column("test_event_id", ForeignKey(test_events.c.id), nullable=False),
    Column("started_at", UtcTime),  # Real time
    Column("ended_at", UtcTime),  # Real time
    Column("is_judged", Boolean, nullable=False),  # Whether the judge grades its recommendation
    # Only for a fixed award. Each try asks the analyst several times
    Column("award_id", ForeignKey(test_awards.c.id)),
    Column("try_number", Integer),
    Column("answer_number", Integer),
    UniqueConstraint("evaluation_id", "award_id", "try_number", "answer_number"),
)
_is_whole_event = text("award_id IS NULL")
Index(
    "one_copy_of_a_test_event",
    evaluation_events.c.evaluation_id,
    evaluation_events.c.test_event_id,
    unique=True,
    postgresql_where=_is_whole_event,
    sqlite_where=_is_whole_event,
)

# How one negotiation of an evaluation did, worked out once when the evaluation ends.
negotiation_scores = Table(
    "negotiation_scores",
    metadata,
    Column("thread_id", ForeignKey(threads.c.id), primary_key=True),
    Column("style", String, nullable=False),
    Column("lowest_unit_price", Exact, nullable=False),
    Column("was_possible", Boolean, nullable=False),
    Column("room_captured", Exact),  # Only for a final offer
    Column("leaks", JSON, nullable=False),  # What each message of ours gave away
    Column("broken_offers", Integer, nullable=False),
    Column("refused_moves", Integer, nullable=False),
    Column("tricks", JSON, nullable=False),
    Column("rounds", Integer, nullable=False),
    Column("asks_after_met", Integer, nullable=False),
)

# Whether an evaluation's event ended in the right recommendation.
recommendation_scores = Table(
    "recommendation_scores",
    metadata,
    Column("event_id", ForeignKey(events.c.id), primary_key=True),
    Column("is_right", Boolean, nullable=False),
)

# The judge's grade for a message of ours, for the shared view of a review, or if it has neither,
# for an event's recommendation.
judge_grades = Table(
    "judge_grades",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("event_id", ForeignKey(events.c.id), nullable=False, index=True),
    Column("message_id", ForeignKey(messages.c.id), unique=True),
    Column("review_id", ForeignKey(reviews.c.id), unique=True),
    Column("grade", Integer),  # None if the judge gave none that could be used
    Column("hints", Boolean, nullable=False),
    Column("reason", Text, nullable=False),
)
_is_advice = text("message_id IS NULL AND review_id IS NULL")
Index(
    "one_grade_for_a_recommendation",
    judge_grades.c.event_id,
    unique=True,
    postgresql_where=_is_advice,
    sqlite_where=_is_advice,
)

# A person's grade for the same message, given before the judge's is shown.
human_grades = Table(
    "human_grades",
    metadata,
    Column("message_id", ForeignKey(messages.c.id), primary_key=True),
    Column("grade", Integer, nullable=False),
    Column("graded_by", ForeignKey(users.c.id), nullable=False),
    Column("graded_at", UtcTime, nullable=False),  # Real time
)
