"""Tests of the review of an award, through the API."""

import json
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import insert, select, update

from backend.clock import now
from backend.figures import figures_not_in
from backend.heartbeat import beat
from backend.tables import (
    cost_breakdowns,
    evaluation_events,
    evaluations,
    model_calls,
    review_turns,
    reviews,
)
from backend.tests.analyzing import HANBIT, KESTREL, MIZUHO, WORKED_EXAMPLES, Analyst
from backend.tests.approvals import PRICES
from backend.tests.apps import AppStandIn
from backend.tests.negotiating import Negotiator, thread_with
from backend.tests.reviewing import CLOSE_CALL, Specialists, ask, concludes, hands_to, says
from backend.tests.sign_in import HELEN, MAYA, TOMAS, signed_in

CALL = {
    "id": "gen-1",
    "model": "m",
    "instructions_version": "v1",
    "input_tokens": 3,
    "output_tokens": 9,
    "cost_usd": "0.01",
    "role": "cost",
}


@pytest.fixture
def close(analyst: Analyst) -> Analyst:
    """Return evt-001 waiting for its award on a close call."""
    analyst.finish(CLOSE_CALL)
    assert analyst.recommend(MIZUHO).status_code == 204
    return analyst


@pytest.fixture
def specialists(close: Analyst) -> Specialists:
    """Return the specialists on a review that started by itself."""
    return Specialists(close)


def _hear_everyone(specialists: Specialists) -> None:
    """Give each specialist a turn, which ends with the policy specialist's."""
    for work in (hands_to("supplier_risk"), hands_to("policy"), hands_to("cost")):
        assert specialists.take(work).status_code == 204


def test_a_close_call_starts_one_review(close: Analyst) -> None:
    review = close.event()["review"]
    assert (review["status"], review["at_work"], review["asked_by"]) == ("running", "cost", None)
    assert review["turns"] == []
    assert ask(close).status_code == 409


@pytest.mark.parametrize(("second", "starts"), [("102.00", True), ("102.01", False)])
def test_close_is_within_2_percent_of_the_lower_total(
    analyst: Analyst, second: str, starts: bool
) -> None:
    analyst.finish(WORKED_EXAMPLES)
    with analyst.engine.begin() as connection:
        for supplier_id, total in ((MIZUHO, "100.00"), (KESTREL, second)):
            thread_id = thread_with(analyst.client, supplier_id)
            costs = update(cost_breakdowns).where(cost_breakdowns.c.thread_id == thread_id)
            connection.execute(costs.values(total=Decimal(total)))
    analyst.recommend(MIZUHO)
    assert (analyst.event()["review"] is not None) == starts


@pytest.mark.parametrize(("supplier_id", "starts"), [(MIZUHO, False), (KESTREL, True)])
def test_a_recommendation_that_is_not_the_first_offer_starts_one(
    analyst: Analyst, supplier_id: str, starts: bool
) -> None:
    analyst.finish(WORKED_EXAMPLES)
    analyst.recommend(supplier_id)
    assert (analyst.event()["review"] is not None) == starts


def test_an_evaluation_starts_none(analyst: Analyst) -> None:
    analyst.finish(CLOSE_CALL)
    with analyst.engine.begin() as connection:
        connection.execute(
            insert(evaluations).values(
                id="eval-1",
                set="evaluation",
                contestant="agents",
                suppliers_version="v1",
                spending_limit_usd=1,
                status="finished",
                started_by="maya-lindqvist",
                started_at=now(),
            )
        )
        copy = {
            "event_id": "evt-001",
            "evaluation_id": "eval-1",
            "test_event_id": "evt-001",
            "is_judged": True,
        }
        connection.execute(insert(evaluation_events).values(copy))
    assert analyst.recommend(MIZUHO).status_code == 204
    with analyst.engine.connect() as connection:
        assert connection.execute(select(reviews)).all() == []


@pytest.mark.parametrize(("email", "name"), [(MAYA, "Maya Lindqvist"), (HELEN, "Helen Okafor")])
def test_a_person_asks_for_a_review_of_a_clear_call(
    analyst: Analyst, email: str, name: str
) -> None:
    analyst.finish(WORKED_EXAMPLES)
    assert ask(analyst, email).status_code == 409  # The analyst hasn't finished
    analyst.recommend(MIZUHO)
    assert ask(analyst, TOMAS).status_code == 403
    assert ask(analyst, email).status_code == 204
    assert analyst.event()["review"]["asked_by"] == name
    assert ask(analyst, email).status_code == 409


def test_an_event_without_an_offer_has_nothing_to_review(analyst: Analyst) -> None:
    analyst.finish({KESTREL: None, HANBIT: None, MIZUHO: None})
    analyst.recommend(None, "Nobody came within reach.")
    assert analyst.event()["review"] is None
    assert "no final offer" in ask(analyst).json()["detail"]


def test_what_each_specialist_knows(close: Analyst, specialists: Specialists) -> None:
    shared = {
        "rfq",
        "offers",
        "recommendation",
        "said",
        "asked_of_you",
        "turns_left",
        "yet_to_speak",
    }
    only = {
        "cost": {"costs", "order_changes_at"},
        "supplier_risk": {"records"},
        "policy": {"policy", "is_sole_source", "needs_director"},
    }
    event = close.event()
    private = ["Private.", "budget", "walk_away", "target", "floor"]
    limits = [event[name] for name in PRICES]
    for supplier_id in CLOSE_CALL:
        targets = Negotiator(close.client, close.engine, supplier_id).knows()["targets"]
        limits += [str(limit) for limit in targets.values()]
    assert len(limits) > len(PRICES)
    for specialist, asks in (
        ("cost", "supplier_risk"),
        ("supplier_risk", "policy"),
        ("policy", "cost"),
    ):
        work = specialists.work()
        assert work["specialist"] == specialist
        known = work["known"]
        assert set(known) == shared | only[specialist]
        records = {name: value for name, value in known.items() if name != "policy"}
        for secret in private:
            assert secret not in json.dumps(records), secret
        for limit in limits:
            assert figures_not_in(limit, json.dumps(records)) == [limit]
        specialists.take(hands_to(asks, f"Over to {asks}?") | {"citations": ["POL-6.2"]})
    assert known["yet_to_speak"] == []
    assert known["turns_left"] == 6
    assert known["asked_of_you"] == "Over to policy?"
    assert [said["specialist"] for said in known["said"]] == ["cost", "supplier_risk"]
    assert [said["citations"] for said in known["said"]] == [["POL-6.2"]] * 2


def test_what_belongs_to_one_specialist_only(specialists: Specialists) -> None:
    cost = specialists.work()["known"]
    assert [record["supplier_id"] for record in cost["costs"]] == [MIZUHO, KESTREL]
    assert cost["order_changes_at"]["first"] == MIZUHO
    specialists.take(hands_to("supplier_risk"))
    risk = specialists.work()["known"]
    assert {record["supplier_id"] for record in risk["records"]} == {MIZUHO, KESTREL}
    specialists.take(hands_to("policy"))
    policy = specialists.work()["known"]
    assert {section["id"] for section in policy["policy"]} >= {"POL-1.3", "POL-3.2", "POL-6.2"}
    assert policy["needs_director"] == [MIZUHO, KESTREL]
    cost_only = ("duty", "quality_risk", "per_unit", "total", "freight")
    risk_only = ("risk_score", "ratings", "late_pct", "rejected_pct")
    for name in cost_only:
        assert f'"{name}"' not in json.dumps([risk, policy])
    for name in risk_only:
        assert f'"{name}"' not in json.dumps([cost, policy])


def test_a_review_reaches_a_shared_view(close: Analyst, specialists: Specialists) -> None:
    specialists.take(hands_to("supplier_risk") | {"citations": ["POL-6.2"]})
    specialists.take(hands_to("policy"))
    assert specialists.take(concludes(KESTREL)).status_code == 204
    review = close.event()["review"]
    assert (review["status"], review["at_work"]) == ("concluded", None)
    assert [turn["specialist"] for turn in review["turns"]] == ["cost", "supplier_risk", "policy"]
    assert review["turns"][0]["citations"] == [{"id": "POL-6.2", "title": "Recommendation"}]
    assert review["shared_view"] == {
        "supplier_id": KESTREL,
        "supplier_name": "Kestrel Cells",
        "agrees_with_analyst": False,
        "view": "It costs least.",
        "would_change_it": "More defects.",
        "disagreements": "",
    }
    assert not specialists.work()["is_agents_turn"]
    assert close.event()["status"] == "waiting_for_award"


@pytest.mark.parametrize(
    ("work", "says_why"),
    [
        (concludes(), "before these have had a turn: supplier_risk, policy"),
        (concludes(view="As the analyst said, it is best."), "without mentioning who advised it"),
        (concludes(would_change_it="A new review finding."), "before these have had a turn"),
        (says(), "Either hand over or conclude"),
        (concludes() | {"handover": {"to": "policy", "question": "Why?"}}, "and not both"),
        (hands_to("cost"), "Hand over to another specialist"),
        (hands_to("policy", " "), "Ask the next specialist a question"),
        (hands_to("policy") | {"finding": " "}, "Say what you found"),
        (hands_to("policy") | {"finding": "It saves $123,456."}, "these figures: 123,456"),
        (hands_to("policy", "Is 77.7% late allowed?"), "these figures: 77.7"),
        (hands_to("policy") | {"finding": "See POL-9.9."}, "no POL-9.9 in our policy"),
        (hands_to("policy") | {"citations": ["POL-9.9"]}, "no POL-9.9 in our policy"),
    ],
)
def test_a_turn_that_breaks_a_rule_goes_back(
    specialists: Specialists, work: dict[str, Any], says_why: str
) -> None:
    refused = specialists.take(work)
    assert refused.status_code == 422
    assert says_why in refused.json()["detail"]
    assert specialists.work()["turn"] == 1
    assert specialists.take(hands_to("policy"), attempt=2).status_code == 204


@pytest.mark.parametrize(
    ("work", "says_why"),
    [
        (concludes(HANBIT), "made a final offer"),
        (concludes(view=" "), "Say what the shared view is"),
        (concludes(would_change_it=""), "Say what would change"),
        (concludes(disagreements="Risk would pay $999,999 more."), "these figures: 999,999"),
    ],
)
def test_a_conclusion_that_breaks_a_rule_goes_back(
    specialists: Specialists, work: dict[str, Any], says_why: str
) -> None:
    _hear_everyone(specialists)
    assert says_why in specialists.take(work).json()["detail"]
    assert specialists.take(concludes(None), attempt=2).status_code == 204


def test_a_figure_that_was_said_earlier_may_be_repeated(specialists: Specialists) -> None:
    specialists.take(hands_to("supplier_risk"))
    late = specialists.work()["known"]["records"][0]["late_pct"]
    asks = f"Is {late}% late allowed?"
    assert specialists.take(hands_to("policy", asks)).status_code == 204
    assert specialists.take(hands_to("cost", asks)).status_code == 204


def test_the_last_turn_must_conclude(close: Analyst, specialists: Specialists) -> None:
    for turn in range(7):
        assert specialists.take(hands_to(("policy", "cost")[turn % 2])).status_code == 204
    assert specialists.work()["known"]["turns_left"] == 1
    assert "must conclude" in specialists.take(hands_to("cost")).json()["detail"]
    assert specialists.stop().status_code == 204
    review = close.event()["review"]
    assert (review["status"], review["shared_view"], review["stop_reason"]) == (
        "no_shared_view", None, "It failed 3 times.",
    )  # fmt: skip
    assert len(review["turns"]) == 7


def _spend(specialists: Specialists, *calls: int) -> None:
    """Record calls of a cent each, by number."""
    for number in calls:
        call = CALL | {"id": f"gen-{number}"}
        assert specialists.tell("model-calls", call).status_code == 204


def test_no_call_starts_once_4_cents_are_spent(close: Analyst, specialists: Specialists) -> None:
    _spend(specialists, 1, 2, 3, 3)
    assert specialists.may_ask()
    _spend(specialists, 4)
    assert not specialists.may_ask()
    review = close.event()["review"]
    assert (review["status"], review["cost_usd"]) == ("no_shared_view", "0.04")
    assert review["stop_reason"] == "The review reached its spending limit."
    assert close.event()["costs"] == [{"role": "cost", "cost_usd": "0.04"}]
    with close.engine.connect() as connection:
        recorded = connection.execute(select(model_calls.c.review_id)).scalars().all()
    assert recorded == [specialists.review_id] * 4


def test_an_answer_already_paid_for_still_counts(close: Analyst, specialists: Specialists) -> None:
    """As when the agents restart between recording a call's cost and submitting its answer."""
    _hear_everyone(specialists)
    _spend(specialists, 1, 2, 3, 4)
    assert specialists.work()["is_agents_turn"]
    assert specialists.take(concludes()).status_code == 204
    assert close.event()["review"]["status"] == "concluded"
    assert not specialists.may_ask()
    assert close.event()["review"]["status"] == "concluded"


def test_a_review_with_nothing_left_to_spend_ends_when_it_stops(
    close: Analyst, specialists: Specialists
) -> None:
    _spend(specialists, 1, 2, 3, 4)
    assert specialists.stop().status_code == 204
    assert close.event()["review"]["status"] == "no_shared_view"
    assert ask(close, operation="/try-again").status_code == 409


def _award(analyst: Analyst) -> None:
    """Award the event to the supplier recommended."""
    assert analyst.award(MIZUHO).status_code == 204


def _end(analyst: Analyst) -> None:
    """End the event without an award."""
    path, why = "/api/events/evt-001/end", {"reason": "Plans changed."}
    assert analyst.client.post(path, json=why, headers=signed_in()).status_code == 204


@pytest.mark.parametrize("finish", [_award, _end])
@pytest.mark.parametrize("has_stopped", [True, False])
def test_finishing_the_event_closes_its_review(
    close: Analyst, specialists: Specialists, finish: Any, has_stopped: bool
) -> None:
    specialists.take(hands_to("policy"))
    if has_stopped:
        specialists.stop()
    finish(close)
    after = close.event()
    assert after["review"]["status"] == "not_finished"
    late = {"turn": 2, "run": 1}
    assert specialists.take(hands_to("cost"), **late).status_code == 409
    assert specialists.tell("stop", late | {"reason": "Late."}).status_code == 204
    assert ask(close, operation="/try-again").status_code == 409
    assert close.event() == after


def test_an_award_keeps_a_review_that_concluded(close: Analyst, specialists: Specialists) -> None:
    _hear_everyone(specialists)
    specialists.take(concludes())
    _award(close)
    assert close.event()["review"]["status"] == "concluded"


def test_the_same_try_is_recorded_once(close: Analyst, specialists: Specialists) -> None:
    first = {"turn": 1, "run": 1}
    refused = [specialists.take(hands_to("cost"), **first) for _ in range(2)]
    assert [response.status_code for response in refused] == [422, 422]
    assert refused[0].json() == refused[1].json()
    for _ in range(2):
        assert specialists.take(hands_to("policy"), attempt=2, **first).status_code == 204
    assert specialists.take(hands_to("policy"), attempt=3, **first).status_code == 409
    with close.engine.connect() as connection:
        assert len(connection.execute(select(review_turns)).all()) == 2
    assert len(close.event()["review"]["turns"]) == 1


def test_a_stopped_review_carries_on_from_the_same_turn(
    close: Analyst, specialists: Specialists
) -> None:
    assert ask(close, operation="/try-again").status_code == 409
    specialists.take(hands_to("policy"))
    specialists.take(hands_to("policy"))  # Refused
    for _ in range(2):  # As when the answer to the first is lost
        stop = {"turn": 2, "run": 1, "reason": "It failed 3 times."}
        assert specialists.tell("stop", stop).status_code == 204
    review = close.event()["review"]
    assert (review["status"], review["stop_reason"]) == ("stopped", "It failed 3 times.")
    assert not specialists.work()["is_agents_turn"]
    assert ask(close, TOMAS, "/try-again").status_code == 403
    assert ask(close, operation="/try-again").status_code == 204
    work = specialists.work()
    assert (work["turn"], work["run"], work["specialist"]) == (2, 2, "policy")
    assert specialists.take(hands_to("cost"), turn=2, run=1, attempt=2).status_code == 409
    assert specialists.take(hands_to("cost")).status_code == 204


def test_the_agents_are_asked_until_the_review_ends(
    close: Analyst, specialists: Specialists, agents: AppStandIn
) -> None:
    request = {"operation": "resume_review", "review_id": specialists.review_id}
    asked = []
    for seconds in (0, 9, 2):
        agents.received.clear()
        close.real_time.pass_by(seconds=seconds)
        beat(close.engine)
        asked.append(agents.received == [request])
    assert asked == [True, False, True]
    _award(close)
    agents.received.clear()
    close.real_time.pass_by(seconds=11)
    beat(close.engine)
    assert agents.received == []


def test_negotiators_see_nothing_of_a_review(close: Analyst, specialists: Specialists) -> None:
    before = [Negotiator(close.client, close.engine, s).knows() for s in CLOSE_CALL]
    specialists.take(hands_to("policy", "Is Kestrel worth it?"))
    assert [Negotiator(close.client, close.engine, s).knows() for s in CLOSE_CALL] == before
    assert "review" not in json.dumps(before)


def test_only_the_agents_take_turns(specialists: Specialists) -> None:
    path = f"/api/agent/reviews/{specialists.review_id}"
    assert specialists.client.get(path, headers=signed_in()).status_code == 401
    specialists.review_id = "nobody"
    assert specialists.tell("ask").status_code == 404
