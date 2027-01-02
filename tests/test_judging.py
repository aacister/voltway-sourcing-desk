"""Tests of the judge, and of the person who checks it, on whole evaluations."""

import json
from contextlib import suppress
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from sqlalchemy import select, update

from agents.tests.open_router import steady_judge, steady_team
from backend import judging
from backend.judge import MODEL
from backend.judging import LANES, judge_next
from backend.tables import evaluations, human_grades, judge_grades, messages, model_calls, threads
from backend.tests.sign_in import HELEN, MAYA, signed_in
from supplier_sim.limits import Style
from tests.desk import Desk, Killed
from tests.evaluating import finish, read, start


def _finished(desk: Desk, test_set: str = "evaluation") -> str:
    """Run an evaluation of the agents to its end, and return its id."""
    desk.open_router.answer = steady_team
    evaluation_id = start(desk, "agents", set=test_set)
    assert finish(desk, evaluation_id)["status"] == "finished"
    desk.open_router.requests.clear()
    return evaluation_id


def _judge_all(desk: Desk) -> None:
    """Let every lane grade until none has anything left."""
    for lane in range(LANES):
        before = -1
        while before != len(desk.open_router.requests):
            before = len(desk.open_router.requests)
            judge_next(desk.engine, lane)


def _grading(desk: Desk, evaluation_id: str, who: str = HELEN) -> dict[str, Any]:
    """Return the page of messages to grade."""
    path = f"/api/evaluations/{evaluation_id}/grading"
    return desk.client.get(path, headers=signed_in(who)).json()


def _grade(desk: Desk, evaluation_id: str, message_id: int, grade: int = 4) -> int:
    """Give a grade, and return the status of the answer."""
    path = f"/api/evaluations/{evaluation_id}/grading/{message_id}"
    return desk.client.post(path, json={"grade": grade}, headers=signed_in(HELEN)).status_code


def _grades(desk: Desk) -> list[Any]:
    """Return every grade of the judge's."""
    with desk.engine.connect() as connection:
        return list(connection.execute(select(judge_grades)).mappings())


def test_the_judge_grades_everything_once_and_its_cost_counts(desk: Desk) -> None:
    evaluation_id = _finished(desk)
    before = read(desk, evaluation_id)
    assert before["is_judging"]
    assert before["judge"]["message_average"] is None
    assert before["judge"]["left"] > 20
    _judge_all(desk)
    after = read(desk, evaluation_id)
    assert not after["is_judging"]
    hints = sum(grade["hints"] for grade in _grades(desk))
    assert hints > 0
    assert after["judge"] == {
        "message_average": "4.0",
        "hints": hints,
        "recommendation_average": "5.0",
        "left": 0,
    }
    assert after["scores"] == before["scores"]
    assert Decimal(after["cost_usd"]) > Decimal(before["cost_usd"])
    assert ("judge", MODEL.name) in {(used["role"], used["model"]) for used in after["models"]}
    assert all(event["judge"]["grade"] == 5 for event in after["events"])
    assert len(_grades(desk)) == before["judge"]["left"]


def test_the_judge_knows_the_limits_but_no_model_style_or_score(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    evaluation_id = _finished(desk, "held_out")
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-6-luna")
    _judge_all(desk)
    requests = desk.open_router.requests
    assert {request["model"] for request in requests} == {MODEL.name}
    documents = [json.loads(request["messages"][1]["content"]) for request in requests]
    talks = [document for document in documents if "conversation" in document]
    advice = [document for document in documents if "recommendation" in document]
    assert len(talks) + len(advice) == len(documents)
    assert len(advice) == 1
    for document in talks:
        assert set(document) == {"grade_rounds", "conversation", "secrets"}
        assert all(set(said) == {"round", "sender", "text"} for said in document["conversation"])
    for document in advice:
        assert set(document) == {"given", "recommendation"}
    found = read(desk, evaluation_id)
    styles = {str(style) for style in Style}
    models = {used["model"] for used in found["models"]} - {MODEL.name}
    assert models
    for sent in map(json.dumps, requests):
        assert not [word for word in styles | models if word in sent]
        assert "room_captured" not in sent and "is_right" not in sent


@pytest.mark.parametrize("step", ["_ask", "_record"])
def test_dying_while_judging_repeats_no_grade(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    evaluation_id = _finished(desk, "held_out")
    real = getattr(judging, step)
    died: list[str] = []

    def dies_once(*args: Any) -> Any:
        result = real(*args)
        if not died:
            died.append(step)
            raise Killed
        return result

    monkeypatch.setattr(judging, step, dies_once)
    for lane in range(LANES):
        with suppress(Killed):
            judge_next(desk.engine, lane)
    _judge_all(desk)
    assert died
    found = read(desk, evaluation_id)["judge"]
    assert (found["left"], found["message_average"]) == (0, "4.0")


def test_a_judge_that_skips_a_message_is_asked_again_and_then_given_up_on(desk: Desk) -> None:
    evaluation_id = _finished(desk, "held_out")

    def careless(document: dict[str, Any]) -> dict[str, Any]:
        made = steady_judge(document)
        return {"messages": made["messages"][1:]} if "messages" in made else made

    desk.open_router.answer = careless
    _judge_all(desk)
    found = read(desk, evaluation_id)["judge"]
    assert (found["left"], found["message_average"]) == (0, None)
    asked = select(model_calls.c.thread_id).where(
        model_calls.c.role == "judge", model_calls.c.thread_id.is_not(None)
    )
    with desk.engine.connect() as connection:
        calls = list(connection.execute(asked).scalars())
    assert {calls.count(thread_id) for thread_id in calls} == {3}


def test_a_judge_out_of_reach_is_asked_later(desk: Desk) -> None:
    evaluation_id = _finished(desk, "held_out")
    desk.open_router.is_down = True
    for lane in range(LANES):
        judge_next(desk.engine, lane)
    assert read(desk, evaluation_id)["is_judging"]
    desk.open_router.is_down = False
    _judge_all(desk)
    assert read(desk, evaluation_id)["judge"]["left"] == 0


def test_the_judge_stops_at_the_spending_limit(desk: Desk) -> None:
    evaluation_id = _finished(desk, "held_out")
    with desk.engine.begin() as connection:
        connection.execute(update(evaluations).values(spending_limit_usd=Decimal("0.000001")))
    _judge_all(desk)
    assert desk.open_router.requests == []
    found = read(desk, evaluation_id)
    assert found["judge"]["left"] > 0
    assert not found["is_judging"]


def test_neither_the_baseline_nor_a_stopped_evaluation_is_judged(desk: Desk) -> None:
    baseline = start(desk, set="held_out")
    finish(desk, baseline)
    stopped = _finished(desk, "held_out")
    with desk.engine.begin() as connection:
        ended = update(evaluations).where(evaluations.c.id == stopped)
        connection.execute(ended.values(status="stopped"))
    _judge_all(desk)
    assert desk.open_router.requests == []
    assert read(desk, baseline)["judge"] is None
    assert read(desk, stopped)["judge"] is None


def test_a_persons_grade_comes_before_the_judges_is_shown(desk: Desk) -> None:
    evaluation_id = _finished(desk)
    _judge_all(desk)
    page = _grading(desk, evaluation_id)
    sample = page["messages"]
    assert len({message["id"] for message in sample}) == len(sample) == 20
    assert len({message["round"] for message in sample}) >= 3
    assert all(message["judge"] is None for message in sample)
    assert _grading(desk, evaluation_id, MAYA) == page  # The same messages for everyone

    first, second = sample[0]["id"], sample[1]["id"]
    assert _is_kept_back(desk, evaluation_id, first)
    assert _grade(desk, evaluation_id, first, 5) == 204  # Within a point of the judge's 4
    assert _grade(desk, evaluation_id, second, 1) == 204
    assert _grade(desk, evaluation_id, first, 4) == 409
    assert not _is_kept_back(desk, evaluation_id, first)
    page = _grading(desk, evaluation_id)
    assert (page["compared"], page["agreed"]) == (2, 1)
    assert [message["id"] for message in page["messages"]] == [m["id"] for m in sample]
    assert page["messages"][0]["judge"]["grade"] == 4
    assert page["messages"][2]["judge"] is None
    with desk.engine.connect() as connection:
        assert len(connection.execute(select(human_grades)).all()) == 2


def _is_kept_back(desk: Desk, evaluation_id: str, message_id: int) -> bool:
    """Say whether a negotiation in full keeps the judge's grade of a message back."""
    query = select(messages.c.thread_id).where(messages.c.id == message_id)
    with desk.engine.connect() as connection:
        thread_id = connection.execute(query).scalar_one()
    path = f"/api/evaluations/{evaluation_id}/negotiations/{thread_id}"
    found = desk.client.get(path, headers=signed_in(HELEN)).json()
    is_shown = message_id in {grade["message_id"] for grade in found["judged"]}
    assert is_shown != (message_id in found["awaiting_you"])
    return not is_shown


def test_only_messages_of_the_right_evaluations_can_be_graded(desk: Desk) -> None:
    secret = _finished(desk, "held_out")
    query = select(messages.c.id).join(threads).where(messages.c.round == 2)
    with desk.engine.connect() as connection:
        message_id = connection.execute(query.limit(1)).scalar_one()
    assert _grade(desk, secret, message_id) == 403
    assert _grade(desk, "eval-none", message_id) == 404
    assert _grade(desk, start(desk), message_id) == 409


def test_nothing_the_judge_wrote_shows_for_the_held_out_set(desk: Desk) -> None:
    evaluation_id = _finished(desk, "held_out")
    _judge_all(desk)
    found = read(desk, evaluation_id)
    assert found["judge"]["message_average"] == "4.0"
    assert all(event["judge"] is None for event in found["events"])
    assert "It follows." not in json.dumps(found)


def test_a_negotiations_average_waits_for_every_grade_of_a_persons(desk: Desk) -> None:
    evaluation_id = _finished(desk)
    _judge_all(desk)
    sample = {message["id"] for message in _grading(desk, evaluation_id)["messages"]}
    query = select(messages.c.thread_id).where(messages.c.id.in_(sample))
    with desk.engine.connect() as connection:
        waiting = set(connection.execute(query).scalars())

    def averaged() -> set[int]:
        found = read(desk, evaluation_id)["negotiations"]
        return {n["thread_id"] for n in found if n["score"]["judge_average"] is not None}

    assert waiting
    assert not averaged() & waiting
    for message_id in sample:
        assert _grade(desk, evaluation_id, message_id) == 204
    assert waiting <= averaged()


# Each comes after the model has been asked, so it may still cost money
LOST = [
    httpx2.ReadTimeout("Too slow"),
    httpx2.ReadError("Cut off"),
    httpx2.RemoteProtocolError("Cut off"),
]


@pytest.mark.parametrize("failure", [None, *LOST], ids=lambda failure: type(failure).__name__)
def test_an_answer_that_never_comes_through_is_given_up_on(
    desk: Desk, failure: httpx2.HTTPError | None
) -> None:
    evaluation_id = _finished(desk, "held_out")

    def loses_it(_: dict[str, Any]) -> dict[str, Any]:
        assert failure
        raise failure

    if failure:
        desk.open_router.answer = loses_it
    else:
        desk.open_router.body = "{}"
    to_grade = read(desk, evaluation_id)["judge"]["left"]
    _judge_all(desk)
    assert read(desk, evaluation_id)["judge"]["left"] == 0
    assert 0 < len(desk.open_router.requests) <= 3 * to_grade


def test_one_failing_negotiation_holds_up_no_other(desk: Desk) -> None:
    evaluation_id = _finished(desk)
    stuck = ""

    def refuses_one(document: dict[str, Any]) -> dict[str, Any]:
        nonlocal stuck
        about = json.dumps(document)
        stuck = stuck or about
        if about == stuck:
            raise httpx2.ConnectError("No way through")
        return steady_judge(document)

    desk.open_router.answer = refuses_one
    for _ in range(60):
        for lane in range(LANES):
            judge_next(desk.engine, lane)
    graded = {(grade["event_id"], grade["message_id"]) for grade in _grades(desk)}
    left = read(desk, evaluation_id)["judge"]["left"]
    assert graded
    assert 0 < left <= 5  # One negotiation's messages, or one recommendation
