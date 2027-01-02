"""Tests of whole award reviews, by the real swarm and backend."""

import json
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from agents import api, award_review, connection, review_work
from agents.tests.open_router import concludes, hands_over, hear_everyone
from backend.review_steps import start
from backend.tables import model_calls, review_turns, reviews
from backend.tests.analyzing import KESTREL, MIZUHO, WORKED_EXAMPLES, Analyst
from backend.tests.approvals import event
from backend.tests.reviewing import CLOSE_CALL, ask, recommend_and_ask
from tests.desk import Desk, Killed, restart


@pytest.fixture
def analyst(desk: Desk) -> Iterator[Analyst]:
    """Return evt-001 with every negotiation over, and the agents at work from then on."""
    desk.apps.sim.on_receipt = desk.apps.agents.on_receipt = lambda _: None
    analyst = Analyst(desk.client, desk.apps.sim, desk.engine, desk.real_time)
    analyst.finish(CLOSE_CALL)
    desk.apps.agents.on_receipt = desk.agents_work
    yield analyst


def _plays(*turns: dict[str, Any]) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Return a model that gives these turns in order, however often it is asked for each."""
    return lambda document: turns[len(document["review"]["said"])]


def _review(desk: Desk) -> dict[str, Any]:
    """Let the agents work, and return the review as people read it."""
    desk.pass_time()
    return event(desk.client)["review"]


def _route(review: dict[str, Any]) -> list[str]:
    """Return who spoke, in order."""
    return [turn["specialist"] for turn in review["turns"]]


@pytest.mark.parametrize(
    "route",
    [
        ["cost", "policy", "supplier_risk"],
        ["cost", "supplier_risk", "cost", "policy"],
        ["cost", "supplier_risk", "policy", "supplier_risk", "cost"],
    ],
)
def test_the_specialists_choose_the_route(desk: Desk, analyst: Analyst, route: list[str]) -> None:
    desk.open_router.answer = _plays(*map(hands_over, route[1:]), concludes(KESTREL))
    recommend_and_ask(analyst)
    review = _review(desk)
    assert _route(review) == route
    assert review["status"] == "concluded"
    assert review["shared_view"]["supplier_id"] == KESTREL
    assert not review["shared_view"]["agrees_with_analyst"]
    instructions = [request["messages"][0]["content"] for request in desk.open_router.requests]
    for specialist, given in zip(route, instructions, strict=True):
        assert f"You are the `{specialist}` specialist" in given
    assert {cost["role"] for cost in event(desk.client)["costs"]} == set(route)


def test_a_review_that_a_person_asked_for(desk: Desk, client: TestClient) -> None:
    desk.apps.sim.on_receipt = desk.apps.agents.on_receipt = lambda _: None
    analyst = Analyst(client, desk.apps.sim, desk.engine, desk.real_time)
    analyst.finish(WORKED_EXAMPLES)
    analyst.recommend(MIZUHO)
    desk.apps.agents.on_receipt = desk.agents_work
    desk.open_router.answer = hear_everyone
    desk.pass_time()
    assert event(client)["review"] is None
    ask(analyst)
    assert _review(desk)["shared_view"]["agrees_with_analyst"]


def test_a_conclusion_that_comes_too_early_goes_back(desk: Desk, analyst: Analyst) -> None:
    def hasty(document: dict[str, Any]) -> dict[str, Any]:
        return hear_everyone(document) if document["refused"] else concludes(MIZUHO)

    desk.open_router.answer = hasty
    recommend_and_ask(analyst)
    review = _review(desk)
    assert (_route(review), review["status"]) == (["cost", "supplier_risk", "policy"], "concluded")
    assert len(desk.open_router.requests) == 5
    with desk.engine.connect() as connection_:
        refusals = connection_.execute(select(review_turns.c.refusal)).scalars().all()
    assert sum("before these have had a turn" in (refusal or "") for refusal in refusals) == 2


def test_a_review_that_would_never_end_stops_at_8_turns(desk: Desk, analyst: Analyst) -> None:
    desk.open_router.answer = lambda document: hands_over(
        "policy" if len(document["review"]["said"]) % 2 == 0 else "cost"
    )
    recommend_and_ask(analyst)
    review = _review(desk)
    assert (len(review["turns"]), review["status"]) == (7, "no_shared_view")
    assert "must conclude" in review["stop_reason"]
    assert len(desk.open_router.requests) == 7 + 3
    desk.pass_time()
    assert len(desk.open_router.requests) == 10


def test_a_review_stops_asking_once_it_has_spent_enough(
    desk: Desk, analyst: Analyst, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("agents.tests.open_router.COST", 0.021)
    desk.open_router.answer = hear_everyone
    recommend_and_ask(analyst)
    review = _review(desk)
    assert (_route(review), review["status"]) == (["cost", "supplier_risk"], "no_shared_view")
    assert review["stop_reason"] == "The review reached its spending limit."
    assert len(desk.open_router.requests) == 2


@pytest.mark.parametrize(
    ("fails", "why"),
    [
        ("down", "The model couldn't be reached"),
        ("rules", "The supplier risk specialist's work broke a rule too often. Hand over"),
    ],
)
def test_three_failed_tries_stop_it_until_somebody_tries_again(
    desk: Desk, analyst: Analyst, monkeypatch: pytest.MonkeyPatch, fails: str, why: str
) -> None:
    def answer(document: dict[str, Any]) -> dict[str, Any]:
        desk.open_router.is_down = fails == "down"  # From the next call on
        return hands_over("supplier_risk")

    monkeypatch.setattr("openai._base_client.BaseClient._calculate_retry_timeout", lambda *_: 0)
    desk.open_router.answer = answer
    recommend_and_ask(analyst)
    review = _review(desk)
    assert (_route(review), review["status"]) == (["cost"], "stopped")
    assert why in review["stop_reason"]
    asked = len(desk.open_router.requests)
    assert asked == 1 + 3
    desk.pass_time()
    assert len(desk.open_router.requests) == asked

    desk.open_router.is_down = False
    desk.open_router.answer = hear_everyone
    assert ask(analyst, operation="/try-again").status_code == 204
    review = _review(desk)
    assert (_route(review), review["status"]) == (["cost", "supplier_risk", "policy"], "concluded")


def test_an_award_while_a_specialist_thinks_closes_the_review(desk: Desk, analyst: Analyst) -> None:
    def awarded_meanwhile(document: dict[str, Any]) -> dict[str, Any]:
        assert analyst.award(MIZUHO).status_code == 204
        return hear_everyone(document)

    desk.open_router.answer = awarded_meanwhile
    recommend_and_ask(analyst)
    review = _review(desk)
    assert (review["status"], review["turns"]) == ("not_finished", [])
    assert event(desk.client)["status"] == "done"
    desk.pass_time()
    assert len(desk.open_router.requests) == desk.calls_recorded() == 1


def test_another_copy_of_the_agents_decides_who_goes_next(desk: Desk, analyst: Analyst) -> None:
    """As when a new version starts: both take the first turn, and the other copy's counts."""

    def beaten_to_it(document: dict[str, Any]) -> dict[str, Any]:
        if not document["review"]["said"]:
            said = {"finding": "Mine first.", "citations": [], "next_step": hands_over("policy")}
            turn = api.ReviewTurn(turn=1, run=1)
            other = said | {"next_step": said["next_step"]["next_step"]}
            assert api.submit_turn(_review_id(desk), turn, 1, other) is None
            return hands_over("supplier_risk")
        return hear_everyone(document)

    desk.open_router.answer = beaten_to_it
    recommend_and_ask(analyst)
    _review(desk)
    review = _review(desk)
    assert (_route(review), review["status"]) == (["cost", "policy", "supplier_risk"], "concluded")
    assert review["turns"][0]["finding"] == "Mine first."
    for request in desk.open_router.requests[1:]:
        instructions, document = (message["content"] for message in request["messages"])
        is_risk = "You are the `supplier_risk` specialist" in instructions
        assert ("records" in json.loads(document)["review"]) == is_risk


def test_a_problem_in_our_code_stops_the_review_until_somebody_tries_again(
    desk: Desk, analyst: Analyst, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk.open_router.answer = hear_everyone
    record = api.record_review_call

    def breaks(review_id: str, role: str, call: dict[str, Any]) -> None:
        if role == "supplier_risk":
            raise RuntimeError("A bug")
        record(review_id, role, call)

    with monkeypatch.context() as patch:
        patch.setattr(api, "record_review_call", breaks)
        recommend_and_ask(analyst)
        review = _review(desk)
    assert (_route(review), review["status"]) == (["cost"], "stopped")
    assert review["stop_reason"] == review_work.WORK_FAILED
    ask(analyst, operation="/try-again")
    assert _route(_review(desk)) == ["cost", "supplier_risk", "policy"]


def test_dying_between_a_turn_and_the_next_loses_nothing(
    desk: Desk, analyst: Analyst, monkeypatch: pytest.MonkeyPatch
) -> None:
    def dies(_: award_review.TurnState) -> None:
        raise Killed

    desk.open_router.answer = hear_everyone
    with monkeypatch.context() as patch:
        patch.setattr(award_review, "hand_over", dies)
        recommend_and_ask(analyst)
        with pytest.raises(Killed):
            desk.pass_time()
    restart()
    assert _route(_review(desk)) == ["cost", "supplier_risk", "policy"]
    assert len(desk.open_router.requests) == desk.calls_recorded() == 3


def _review_id(desk: Desk) -> str:
    """Return the id of the one review."""
    with desk.engine.connect() as connection_:
        return connection_.execute(select(reviews.c.id)).scalar_one()


class DiesAt:
    """Kills the process once, before or after the agents' nth call over the network."""

    def __init__(self, nth: int, after: bool) -> None:
        """Wait for that call."""
        self.nth = nth
        self.after = after
        self.calls = 0

    def around(self, real: Callable[..., Any]) -> Callable[..., Any]:
        """Return a way to send that dies at the call."""

        def sends(*args: Any, **kwargs: Any) -> Any:
            self.calls += 1
            dies = self.calls == self.nth
            if dies and not self.after:
                raise Killed
            result = real(*args, **kwargs)
            if dies:
                raise Killed
            return result

        return sends


def test_dying_at_any_call_leaves_no_turn_missing_or_repeated(
    desk: Desk, analyst: Analyst, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Over and over on one event, with a route that goes back to a specialist."""
    route = ["cost", "supplier_risk", "cost", "policy"]
    desk.open_router.answer = _plays(*map(hands_over, route[1:]), concludes(KESTREL))
    desk.apps.agents.on_receipt = lambda _: None
    analyst.recommend(MIZUHO)
    desk.apps.agents.on_receipt = desk.agents_work
    backend, model = connection.client().request, desk.open_router.handle
    nth, after, killed = 1, False, 0
    while True:
        _start_over(desk)
        asked_before = len(desk.open_router.requests)
        dies = DiesAt(nth, after)
        monkeypatch.setattr(connection.client(), "request", dies.around(backend))
        monkeypatch.setattr(desk.open_router, "handle", dies.around(model))
        if dies.nth > 100:
            raise AssertionError("The review never ended")
        try:
            desk.pass_time()
        except Killed:
            killed += 1
        else:
            break  # It ended before the call that was to kill it
        restart()
        review = _review(desk)
        assert (_route(review), review["status"]) == (route, "concluded"), (nth, after)
        extra = len(desk.open_router.requests) - asked_before - len(route)
        assert extra <= 1, (nth, after)
        assert desk.calls_recorded() == len(route), (nth, after)
        nth, after = (nth, True) if not after else (nth + 1, False)
    assert killed == 2 * (1 + 5 * len(route))  # Reading the work once, and five calls each turn


def _start_over(desk: Desk) -> None:
    """Replace the event's review with a new one."""
    with desk.engine.begin() as connection_:
        for table in (model_calls, review_turns, reviews):
            connection_.execute(delete(table))
        assert start(connection_, "evt-001", None)
        assert connection_.execute(select(func.count()).select_from(reviews)).scalar_one() == 1
