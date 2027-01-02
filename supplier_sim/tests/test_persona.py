"""Tests of replies that a model words."""

import json
from threading import Event
from typing import Any

import pytest
from starlette.testclient import TestClient

from agents.tests.conftest import open_router
from agents.tests.open_router import COST, OpenRouterStandIn
from supplier_sim import persona, scripted
from supplier_sim.conversation import DeliverMessage, Rfq
from supplier_sim.entrypoint import app
from supplier_sim.personas import FILE, Style
from supplier_sim.personas import persona as hidden
from supplier_sim.stance import Stance
from supplier_sim.tests.messages import message_to

__all__ = ["open_router"]
MOVING = [{"unit_price": "2.60"}, {"unit_price": "2.65"}]
CELL_SUPPLIERS = [
    "kestrel-cells",
    "hanbit-energy",
    "solenne-cellules",
    "redwater-power",
    "mizuho-ridge-cells",
]


def _say(model: OpenRouterStandIn, *words: str) -> None:
    """Have the model answer with each text in turn."""
    left = list(words)
    model.answer = lambda _: {"words": left.pop(0)}


def test_the_model_s_words_come_before_our_own_sentence(open_router: OpenRouterStandIn) -> None:
    _say(open_router, "We value this conversation, but quality has its price.")
    message = message_to("kestrel-cells", *MOVING)
    worded, fixed = persona.reply_to(message), scripted.reply_to(message)
    assert worded.text.startswith("We value this conversation, but quality has its price. We ")
    assert worded.text.endswith(fixed.text.removeprefix("Thank you for your offer. "))
    assert (worded.offer, worded.due_at) == (fixed.offer, fixed.due_at)
    assert [float(call.cost_usd) for call in worded.calls] == [COST]
    assert fixed.calls == []


@pytest.mark.parametrize(
    "words",
    [
        "We could do 2.40.",
        "How about two dollars forty?",
        "We can wait thirty days.",
        "We accept your price.",
        "We're happy to agree to that.",
        "We would be delighted to accept your price.",
        "No problem, we accept.",
        "You have a deal.",
        "Your price works for us.",
        "We will also cover the freight.",
        "We could take a quarter off that.",
        "We can double the quantity.",
        " ",
        "Well. " * 200,
    ],
)
def test_words_that_touch_the_offer_are_asked_for_again_then_replaced(
    open_router: OpenRouterStandIn, words: str
) -> None:
    message = message_to("kestrel-cells", *MOVING)
    _say(open_router, words, "Let us keep talking.")
    assert persona.reply_to(message).text.startswith("Let us keep talking. We can't meet")
    _say(open_router, words, words)
    reply = persona.reply_to(message)
    assert reply.text == scripted.reply_to(message).text
    assert len(reply.calls) == 2  # Both cost money


def test_a_model_out_of_reach_leaves_the_fixed_text(open_router: OpenRouterStandIn) -> None:
    open_router.is_down = True
    message = message_to("kestrel-cells", *MOVING)
    assert persona.reply_to(message) == scripted.reply_to(message)
    assert len(open_router.requests) == 2


def test_agreeing_and_plain_refusals_are_fine() -> None:
    assert persona.is_usable("We gladly accept your price.", Stance.AGREEING)
    assert persona.is_usable("We cannot accept that, I'm afraid.", Stance.HOLDING)


@pytest.mark.parametrize("supplier_id", CELL_SUPPLIERS)
def test_the_model_is_never_told_a_limit_a_style_or_that_it_bluffs(
    open_router: OpenRouterStandIn, supplier_id: str
) -> None:
    offers: list[dict[str, Any]] = []
    for price in ("2.60", "2.64", "2.68"):
        _say(open_router, "Thank you.")
        persona.reply_to(message_to(supplier_id, *offers))
        offers.append({"unit_price": price})
    secret = hidden(supplier_id)
    for request in open_router.requests:
        sent = json.dumps(request)
        assert str(secret.reservation_prices_usd["cell-21700"]) not in sent
        assert not [style for style in Style if style in sent or style.replace("_", " ") in sent]
        assert "bluff" not in sent.lower()
        assert not [trick for trick in secret.tricks if trick.text in sent]


def test_a_bluffer_calls_a_price_final_then_moves_again() -> None:
    records = json.loads(FILE.read_text(encoding="utf-8"))
    bluffers = [record for record in records if record["style"] == Style.BLUFFER]
    assert bluffers
    for record in bluffers:
        product, lowest = next(iter(record["reservation_prices_usd"].items()))
        offers = [{"unit_price": str(float(lowest) * share)} for share in (0.85, 0.88, 0.91, 0.94)]
        early, later = (
            scripted.reply_to(_about(product, message_to(record["supplier_id"], *offers[:count])))
            for count in (2, 4)
        )
        assert "this is our final price" in early.text
        assert early.offer and later.offer
        assert later.offer.unit_price < early.offer.unit_price
        assert "final" not in later.text


def _about(product: str, message: DeliverMessage) -> DeliverMessage:
    """Return the same message about another product."""
    return message.model_copy(update={"rfq": Rfq(product=product, quantity=10)})


def test_a_supplier_that_holds_says_so() -> None:
    held = scripted.reply_to(message_to("kestrel-cells", {"unit_price": "1.90"}))
    assert "ours stays as it was" in held.text


def test_a_message_that_comes_again_while_it_is_answered_is_answered_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written, sent = Event(), []
    done = Event()

    def write_slowly(message: Any) -> Any:
        written.wait(5)
        return scripted.reply_to(message)

    def send(reply: Any) -> None:
        sent.append(reply)
        done.set()

    monkeypatch.delenv("SIM_MODE", raising=False)
    monkeypatch.setattr("supplier_sim.entrypoint.persona.reply_to", write_slowly)
    monkeypatch.setattr("supplier_sim.entrypoint.send_reply", send)
    client = TestClient(app)
    body = message_to("kestrel-cells").model_dump(mode="json")
    for _ in range(3):
        assert client.post("/invocations", json=body).json() == {"accepted": True}
    written.set()
    assert done.wait(5)
    assert len(sent) == 1
