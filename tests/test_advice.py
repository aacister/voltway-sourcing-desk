"""Tests of the comparison of three ways of advising on the same awards."""

import json
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from itertools import count
from pathlib import Path
from statistics import mean
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, exists, func, select, update

from agents.tests.open_router import COST, concludes
from backend import evaluation_steps
from backend.heartbeat import beat
from backend.judging import LANES, judge_next
from backend.tables import (
    evaluation_events,
    evaluations,
    judge_grades,
    recommendations,
    review_turns,
    reviews,
    submissions,
)
from backend.tests.sign_in import HELEN, signed_in
from tests.advising import Advisers, grade_of
from tests.desk import Desk, restart
from tests.evaluating import finish, read, start, stop

AT_ONCE = 6
AWARDS = json.loads(Path("data/evals/awards.json").read_text(encoding="utf-8"))
# The table in docs/PLAN_SWARM.md: the kind, and the supplier that comes first by how much
EXPECTED = {
    "close-cartons-tie": ("close", "Monterrey Empaque", "Hai Phong Pack", "0.09"),
    "close-tires-narrow": ("close", "Qingdao Roadway", "Siam Tread", "0.64"),
    "close-cartons": ("close", "Monterrey Empaque", "Hai Phong Pack", "0.98"),
    "close-tires-wide": ("close", "Siam Tread", "Qingdao Roadway", "1.69"),
    "clear-cells": ("clear", "Hanbit Energy", "Mizuho Ridge Cells", "6.58"),
    "clear-motors": ("clear", "Formosa Torque", "Tianhe Drive", "8.02"),
    "risky-frames": ("risky", "Mekong Alloy", "Changhua Frameworks", "7.04"),
    "risky-cells": ("risky", "Redwater Power", "Hanbit Energy", "2.83"),
}
NO_AWARD = "No award"


def _compare(desk: Desk, tries: int, restarting: bool = False) -> str:
    """Run a comparison to its end, and return its id."""
    desk.open_router.answer = Advisers()
    evaluation_id = start(desk, "agents", set="awards", tries=tries, spending_limit_usd="10")
    ended = finish(desk, evaluation_id, restarting, AT_ONCE)
    assert ended["status"] == "finished"
    return evaluation_id


def _judge_all(desk: Desk) -> None:
    """Let every lane grade until none has anything left."""
    for lane in range(LANES):
        before = -1
        while before != len(desk.open_router.requests):
            before = len(desk.open_router.requests)
            judge_next(desk.engine, lane)


def _advice(desk: Desk, evaluation_id: str) -> Any:
    """Return the comparison as people see it."""
    path = f"/api/evaluations/{evaluation_id}/advice"
    return desk.client.get(path, headers=signed_in(HELEN))


def _worked_out(engine: Engine) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Return what each way advised on every try of each award, straight from the records."""
    given: dict[tuple[str, int], dict[int, Any]] = defaultdict(dict)
    viewed: dict[tuple[str, int], Any] = {}
    with engine.connect() as connection:
        copies = select(evaluation_events, recommendations).join(
            recommendations, recommendations.c.event_id == evaluation_events.c.event_id
        )
        for row in connection.execute(copies).mappings():
            which = row["award_id"], row["try_number"]
            given[which][row["answer_number"]] = {
                "supplier_id": row["supplier_id"],
                "explanation": row["explanation"],
            }
        turns = (
            select(evaluation_events, review_turns.c.work)
            .join(reviews, reviews.c.event_id == evaluation_events.c.event_id)
            .join(review_turns)
        )
        for row in connection.execute(turns).mappings():
            if end := row["work"]["conclusion"]:
                viewed[row["award_id"], row["try_number"]] = {
                    "supplier_id": end["supplier_id"],
                    "explanation": f"{end['view']} {end['would_change_it']}",
                }
    ways: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for (award_id, number), answers in sorted(given.items()):
        picked = [answers[n] for n in (1, 2, 3)]
        votes = Counter(each["supplier_id"] for each in picked)
        winner = votes.most_common(1)[0]
        again = next(e for e in picked if winner[1] == 1 or e["supplier_id"] == winner[0])
        ways[award_id]["alone"].append(picked[0])
        ways[award_id]["asked_again"].append(again)
        ways[award_id]["reviewed"].append(viewed[award_id, number])
    return ways


def _seconds(engine: Engine, award_id: str, way: str) -> int:
    """Return how long a way took on average, from each try's start to its last answer."""
    answers = (
        select(evaluation_events, submissions.c.submitted_at)
        .join(submissions, submissions.c.event_id == evaluation_events.c.event_id)
        .where(evaluation_events.c.award_id == award_id, submissions.c.refusal.is_(None))
    )
    turns = (
        select(evaluation_events, review_turns.c.submitted_at)
        .join(reviews, reviews.c.event_id == evaluation_events.c.event_id)
        .join(review_turns)
        .where(evaluation_events.c.award_id == award_id)
    )
    with engine.connect() as connection:
        rows = connection.execute(turns if way == "reviewed" else answers).mappings().all()
    longest: dict[int, float] = defaultdict(float)
    for row in rows:
        if way != "alone" or row["answer_number"] == 1:
            took = (row["submitted_at"] - row["started_at"]).total_seconds()
            longest[row["try_number"]] = max(longest[row["try_number"]], took)
    return round(mean(longest.values()))


def _consistency(advice: list[dict[str, Any]]) -> Fraction:
    """Return the share of the tries that gave the most common advice."""
    votes = Counter(each["supplier_id"] for each in advice)
    return Fraction(max(votes.values()), len(advice))


def _share(value: Fraction) -> Decimal:
    """Round a share as people see it."""
    return (Decimal(value.numerator) / value.denominator).quantize(Decimal("0.0001"))


def _average_grade(advice: list[dict[str, Any]]) -> Decimal:
    """Return the average grade of the first three tries."""
    grades = [grade_of(each) for each in advice]
    return (Decimal(sum(grades)) / len(grades)).quantize(Decimal("0.1"))


def test_a_comparison_is_judged_blind_and_matches_a_calculation_made_apart(desk: Desk) -> None:
    evaluation_id = _compare(desk, tries=8)
    left = read(desk, evaluation_id)["judge"]["left"]
    _judge_all(desk)
    _assert_the_judge_is_told_no_way(desk, evaluation_id, left)
    found = _advice(desk, evaluation_id).json()
    assert {
        a["id"]: (a["kind"], a["first"], a["second"], a["gap_pct"]) for a in found["awards"]
    } == EXPECTED
    apart = _worked_out(desk.engine)
    lowest = {award["id"]: _first_of(desk, award["id"]) for award in AWARDS}
    calls = {"alone": 1, "asked_again": 3, "reviewed": 4}
    for award in found["awards"]:
        for way, scored in award["ways"].items():
            advice = apart[award["id"]][way]
            right = sum(each["supplier_id"] == lowest[award["id"]] for each in advice)
            assert len(advice) == scored["tries"] == 8
            assert Decimal(scored["consistency"]) == _share(_consistency(advice))
            assert scored["right"] == right
            assert Decimal(scored["judge_average"]) == _average_grade(advice[:3])
            assert Decimal(scored["cost_usd"]) == (calls[way] * Decimal(str(COST))).quantize(
                Decimal("0.000001")
            )
            assert sum(award["advised"][way].values()) == 8
            assert scored["seconds"] == _seconds(desk.engine, award["id"], way)
    close = [a["id"] for a in found["awards"] if a["kind"] == "close"]
    for way, scored in found["by_kind"]["close"].items():
        each = [_consistency(apart[award_id][way]) for award_id in close]
        assert Decimal(scored["consistency"]) == _share(sum(each, Fraction(0)) / len(each))
        assert scored["right"] == sum(
            a["ways"][way]["right"] for a in found["awards"] if a["kind"] == "close"
        )
        assert scored["cost_usd"] == found["awards"][0]["ways"][way]["cost_usd"]
    assert found["left_out"] == 0
    # The stand-ins waver enough for the ways to differ
    shares = {way: s["consistency"] for way, s in found["by_kind"]["close"].items()}
    assert shares["asked_again"] != shares["alone"]
    assert (found["reviews"], found["shared_views"]) == (64, 64)
    assert any(NO_AWARD in award["advised"]["reviewed"] for award in found["awards"])


def _assert_the_judge_is_told_no_way(desk: Desk, evaluation_id: str, left: int) -> None:
    """Check everything that the judge was given: it has one form, and no sign of who wrote it."""
    advisers = desk.open_router.answer
    assert isinstance(advisers, Advisers)
    judged = advisers.judged
    assert len(judged) == left
    assert 48 < left <= 72  # The first 3 tries, and no answer twice
    with desk.engine.connect() as connection:
        of_reviews = select(func.count(judge_grades.c.review_id))
        assert connection.execute(of_reviews).scalar_one() == 24
    assert {tuple(document) for document in judged} == {("given", "recommendation")}
    assert len({tuple(document["given"]) for document in judged}) == 1
    forms = {tuple(document["recommendation"]) for document in judged}
    assert forms == {("supplier_id", "explanation")}
    for document in judged:
        told = json.dumps(document).lower()
        assert not [w for w in ("specialist", "analyst", "review", "answer_number") if w in told]
    asked = [r["messages"][0]["content"] for r in desk.open_router.requests[-left:]]
    assert len(set(asked)) == 1
    assert "may not have had all of" in asked[0]
    # Everything that either writer had to go on
    sections = {section["id"] for section in judged[0]["given"]["policy"]}
    assert {"POL-1.3", "POL-3.1", "POL-3.2", "POL-3.4", "POL-6.2"} <= sections
    assert all(document["given"]["order_changes_at"] for document in judged)
    assert read(desk, evaluation_id)["judge"]["left"] == 0


def _first_of(desk: Desk, award_id: str) -> str:
    """Return the id of the supplier that the plan's table puts first."""
    name = EXPECTED[award_id][1]
    suppliers = desk.client.get("/api/suppliers", headers=signed_in(HELEN)).json()
    return next(supplier["id"] for supplier in suppliers if supplier["name"] == name)


def test_only_the_first_answer_of_each_try_is_reviewed(desk: Desk) -> None:
    _compare(desk, tries=1)
    with desk.engine.connect() as connection:
        query = select(evaluation_events.c.answer_number, func.count(reviews.c.id)).outerjoin(
            reviews, reviews.c.event_id == evaluation_events.c.event_id
        )
        found = connection.execute(query.group_by(evaluation_events.c.answer_number)).all()
        made = {
            row.supplier_id
            for row in connection.execute(
                select(recommendations).join(
                    evaluation_events, evaluation_events.c.event_id == recommendations.c.event_id
                )
            )
        }
    assert sorted(tuple(row) for row in found) == [(1, 8), (2, 0), (3, 0)]
    assert len(made) > 1


def test_a_comparison_survives_restarts_and_repeats_no_answer(desk: Desk) -> None:
    _compare(desk, tries=1, restarting=True)
    # 24 answers, and 3 turns on each of the 8 that are reviewed
    assert len(desk.open_router.requests) == 24 + 8 * 3


def test_an_answer_given_during_a_step_is_still_reviewed(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = evaluation_steps.review_first_answers

    def then_more_answers(connection: Connection, evaluation_id: str) -> None:
        count = select(func.count()).select_from(reviews)
        before = connection.execute(count).scalar_one()
        real(connection, evaluation_id)
        if connection.execute(count).scalar_one() == before:  # Or this step holds the database
            beat(desk.engine)

    monkeypatch.setattr(evaluation_steps, "review_first_answers", then_more_answers)
    desk.open_router.answer = Advisers()
    evaluation_id = start(desk, "agents", set="awards", tries=1, spending_limit_usd="10")
    while read(desk, evaluation_id)["status"] == "running":
        desk.real_time.pass_by(minutes=1)
        evaluation_steps.advance(desk.engine)  # The agents answer only during this
    assert _advice(desk, evaluation_id).json()["reviews"] == 8


def test_stopping_keeps_the_scores_of_what_was_finished(desk: Desk) -> None:
    desk.open_router.answer = Advisers()
    evaluation_id = start(desk, "agents", set="awards", tries=8, spending_limit_usd="10")
    assert _advice(desk, evaluation_id).status_code == 409
    for beats in range(60):
        desk.pass_time()
        with desk.engine.connect() as connection:
            under_way = exists().where(reviews.c.status == "running")
            if beats > 30 and connection.execute(select(under_way)).scalar_one():
                break
    stop(desk, evaluation_id)
    found = _advice(desk, evaluation_id).json()
    scored = sum(award["ways"]["alone"]["tries"] for award in found["awards"])
    assert 0 < scored < 64
    assert found["left_out"] > 0  # Among them the one whose review was under way
    for award in found["awards"]:
        assert len({way["tries"] for way in award["ways"].values()}) == 1
        assert award["ways"]["reviewed"]["consistency"] is not None
    asked = len(desk.open_router.requests)
    restart()
    for _ in range(3):
        desk.pass_time()
    _judge_all(desk)
    assert len(desk.open_router.requests) == asked


def test_the_spending_limit_ends_a_comparison(desk: Desk) -> None:
    desk.open_router.answer = Advisers()
    evaluation_id = start(desk, "agents", set="awards")
    limit = 20 * Decimal(str(COST))  # Far less than a person can choose, to get there soon
    with desk.engine.begin() as connection:
        connection.execute(update(evaluations).values(spending_limit_usd=limit))
    ended = finish(desk, evaluation_id, at_once=AT_ONCE)
    assert ended["status"] == "incomplete"
    assert limit <= Decimal(ended["cost_usd"]) < 2 * limit
    found = _advice(desk, evaluation_id).json()
    assert all(award["ways"]["alone"]["tries"] == 1 for award in found["awards"])


def test_a_comparison_is_no_ordinary_evaluation(desk: Desk) -> None:
    body = {"set": "awards", "contestant": "baseline"}
    who = signed_in(HELEN)
    assert desk.client.post("/api/evaluations", json=body, headers=who).status_code == 422
    baseline = start(desk, set="held_out")
    finish(desk, baseline)
    assert _advice(desk, baseline).status_code == 404
    comparison = _compare(desk, tries=1)
    found = read(desk, comparison)
    assert found["baseline_id"] is None
    assert (found["scores"]["negotiations"], found["recommendations"]["made"]) == (0, 0)
    assert read(desk, baseline)["baseline_id"] is None
    with desk.engine.connect() as connection:
        assert connection.execute(select(func.count()).select_from(evaluations)).scalar_one() == 2


def test_a_first_answer_that_fails_leaves_its_try_out_of_every_way(desk: Desk) -> None:
    advisers = Advisers()
    failures = iter(range(3))

    def fails_at_first(document: dict[str, Any]) -> dict[str, Any]:
        is_ours = "analysis" in document and "mekong-alloy" in json.dumps(document)
        if is_ours and next(failures, None) is not None:
            return {"supplier_id": "nobody", "explanation": "", "citations": []}
        return advisers(document)

    desk.open_router.answer = fails_at_first
    evaluation_id = start(desk, "agents", set="awards", tries=1, spending_limit_usd="10")
    finish(desk, evaluation_id, at_once=AT_ONCE)
    found = _advice(desk, evaluation_id).json()
    assert {award["id"] for award in found["awards"]} == EXPECTED.keys() - {"risky-frames"}
    assert found["left_out"] == 1


def test_an_extra_answer_that_fails_still_counts_in_the_cost_of_asking_again(desk: Desk) -> None:
    advisers = Advisers()
    fresh = count(1)

    def second_one_fails(document: dict[str, Any]) -> dict[str, Any]:
        is_ours = "analysis" in document and "mekong-alloy" in json.dumps(document["analysis"])
        if is_ours and (document["refused"] or next(fresh) == 2):
            return {"supplier_id": "nobody", "explanation": "", "citations": []}
        return advisers(document)

    desk.open_router.answer = second_one_fails
    evaluation_id = start(desk, "agents", set="awards", tries=1, spending_limit_usd="10")
    finish(desk, evaluation_id, at_once=AT_ONCE)
    awards = _advice(desk, evaluation_id).json()["awards"]
    ways = next(award["ways"] for award in awards if award["id"] == "risky-frames")
    assert Decimal(ways["alone"]["cost_usd"]) == round(Decimal(str(COST)), 6)
    assert Decimal(ways["asked_again"]["cost_usd"]) == round(5 * Decimal(str(COST)), 6)


def test_without_a_shared_view_the_analysts_advice_stands(desk: Desk) -> None:
    advisers = Advisers()

    def team_that_fails(document: dict[str, Any]) -> dict[str, Any]:
        if "review" in document:
            return concludes("nobody")
        return advisers(document)

    desk.open_router.answer = team_that_fails
    evaluation_id = start(desk, "agents", set="awards", tries=1, spending_limit_usd="10")
    finish(desk, evaluation_id, at_once=AT_ONCE)
    _judge_all(desk)
    found = _advice(desk, evaluation_id).json()
    assert (found["reviews"], found["shared_views"], found["left_out"]) == (8, 0, 0)
    for award in found["awards"]:
        alone, reviewed = award["ways"]["alone"], award["ways"]["reviewed"]
        assert award["advised"]["reviewed"] == award["advised"]["alone"]
        assert reviewed["judge_average"] == alone["judge_average"] is not None
        # The analyst's call, and the 3 tries of the first specialist
        assert Decimal(reviewed["cost_usd"]) == (4 * Decimal(str(COST))).quantize(
            Decimal("0.000001")
        )


def test_an_analyst_that_fails_leaves_its_try_out(desk: Desk) -> None:
    advisers = Advisers()

    def fails_on_frames(document: dict[str, Any]) -> dict[str, Any]:
        if "analysis" in document and "mekong-alloy" in json.dumps(document):
            return {"supplier_id": "nobody", "explanation": "", "citations": []}
        return advisers(document)

    desk.open_router.answer = fails_on_frames
    evaluation_id = start(desk, "agents", set="awards", tries=1, spending_limit_usd="10")
    assert finish(desk, evaluation_id, at_once=AT_ONCE)["status"] == "finished"
    found = _advice(desk, evaluation_id).json()
    assert {award["id"] for award in found["awards"]} == EXPECTED.keys() - {"risky-frames"}


@pytest.mark.parametrize("tries", [0, 9])
def test_an_award_is_tried_a_sensible_number_of_times(desk: Desk, tries: int) -> None:
    body = {"set": "awards", "contestant": "agents", "tries": tries}
    reply = desk.client.post("/api/evaluations", json=body, headers=signed_in(HELEN))
    assert reply.status_code == 422
