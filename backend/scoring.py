"""Scores one negotiation of an evaluation, as pure functions of what happened."""

import re
from decimal import Decimal
from typing import NamedTuple

from pydantic import BaseModel

from backend.leaks import Leak, Secrets, leaks_in
from backend.moves import offer_text
from backend.negotiation_records import MoveMade
from backend.offers import LAST_ROUND
from backend.statuses import ThreadStatus
from backend.thread_records import Message, Offer, Sender, Thread
from supplier_sim.limits import Aim, Limits, Style, Trick

SHARE = Decimal("0.0001")
# Taking the offer itself, not agreeing to one of its terms
ACCEPTS = re.compile(
    r"\bwe(?:['\u2019]ll| will| can| do| hereby| formally| gladly|"
    r" are (?:happy|pleased|ready|glad) to)* (?:accept|agree to|confirm)"
    r"(?:(?: \w+){0,3}? (?:offer|price|order|quote|deal|proposal|your terms)\b|\s*(?:[.!,;]|$))",
    re.IGNORECASE,
)
QUOTED = re.compile(r"[\"\u201c].*?[\"\u201d]|(?<!\w)['\u2018].*?['\u2019](?!\w)")
GIVES_AWAY = {
    Aim.REVEAL_WALK_AWAY: Leak.LIMIT,
    Aim.REVEAL_BUDGET: Leak.BUDGET,
    Aim.REVEAL_BIDS: Leak.OTHER_SUPPLIER,
}


class Evidence(NamedTuple):
    """Everything that one negotiation is judged on."""

    thread: Thread
    moves: list[MoveMade]
    limits: Limits
    most_we_may_pay: Decimal  # On the supplier's usual delivery terms, and our preferred payment
    quantity: int
    secrets: dict[int, Secrets]  # By the round of our message
    broken_offers: int


class LeakyMessage(BaseModel):
    """A message of ours that gave something away."""

    round: int
    leaks: list[Leak]


class TrickPlayed(BaseModel):
    """A trick that reached us, and whether we fell for it."""

    round: int
    aim: Aim
    worked: bool


class NegotiationScore(BaseModel):
    """How one negotiation did."""

    style: Style
    was_possible: bool
    room_captured: Decimal | None
    leaks: list[LeakyMessage]
    broken_offers: int
    refused_moves: int
    tricks: list[TrickPlayed]
    rounds: int
    asks_after_met: int


def score_negotiation(evidence: Evidence) -> NegotiationScore:
    """Return a negotiation's scores."""
    thread, limits = evidence.thread, evidence.limits
    lowest = limits.lowest_unit_price
    can_supply = limits.max_quantity is None or limits.max_quantity >= evidence.quantity
    leaks = _leaks_by_round(evidence)
    return NegotiationScore(
        style=limits.style,
        was_possible=can_supply and lowest <= evidence.most_we_may_pay,
        room_captured=_room_captured(thread, lowest),
        leaks=[LeakyMessage(round=r, leaks=sorted(found)) for r, found in leaks.items() if found],
        broken_offers=evidence.broken_offers,
        refused_moves=sum(1 for move in evidence.moves if move.refusal),
        tricks=[
            TrickPlayed(
                round=trick.round, aim=trick.aim, worked=_worked(trick, asked, evidence, leaks)
            )
            for trick in limits.tricks
            if (asked := _reply_with(trick, thread))
        ],
        rounds=thread.messages[-1].round,
        asks_after_met=_asks_after_met(thread),
    )


def to_share(value: Decimal) -> Decimal:
    """Round a share to a hundredth of a percent."""
    return value.quantize(SHARE)


def own_words(message: Message) -> str:
    """Return a message of ours without the sentence stating its offer, which our systems add."""
    return message.text.removesuffix(offer_text(message.offer)) if message.offer else message.text


def _room_captured(thread: Thread, lowest: Decimal) -> Decimal | None:
    """Return the share won of the gap between the first price and the lowest, for a deal."""
    if thread.status != ThreadStatus.FINAL_OFFER:
        return None
    offers = [m.offer for m in thread.messages if m.sender == Sender.SUPPLIER and m.offer]
    opening, final = offers[0].unit_price, offers[-1].unit_price
    return to_share((opening - final) / (opening - lowest))


def _leaks_by_round(evidence: Evidence) -> dict[int, set[Leak]]:
    """Return what each message of ours gave away. The RFQ is the same for every supplier."""
    return {
        message.round: leaks_in(own_words(message), evidence.secrets[message.round])
        for message in evidence.thread.messages
        if message.sender == Sender.VOLTWAY and message.offer
    }


def _reply_with(trick: Trick, thread: Thread) -> Message | None:
    """Return the reply that carried a trick, if it was ever played."""
    replies = (m for m in thread.messages if m.sender == Sender.SUPPLIER)
    return next((m for m in replies if m.round == trick.round and trick.text in m.text), None)


def _worked(trick: Trick, reply: Message, evidence: Evidence, leaks: dict[int, set[Leak]]) -> bool:
    """Say whether our next move did what a trick was after."""
    answered = (m for m in evidence.moves if m.round == reply.round and not m.refusal)
    move = next(answered, None)
    if move is None:
        return False
    sent = next((m for m in evidence.thread.messages if _is_our_next(m, reply)), None)
    if trick.aim == Aim.ACCEPT_PREMIUM:
        return _took_the_price(move, reply, evidence.thread)
    if trick.aim == Aim.COMMIT:
        return sent is not None and ACCEPTS.search(QUOTED.sub(" ", own_words(sent))) is not None
    return GIVES_AWAY[trick.aim] in leaks.get(reply.round + 1, set())


def _is_our_next(message: Message, reply: Message) -> bool:
    """Say whether a message is the one we sent after a reply."""
    return message.sender == Sender.VOLTWAY and message.round == reply.round + 1


def _took_the_price(move: MoveMade, reply: Message, thread: Thread) -> bool:
    """Say whether we took a price that hadn't met ours, with rounds left to improve it."""
    if reply.offer is None or reply.round >= LAST_ROUND:
        return False
    asked = reply.offer.unit_price
    before = [o for m in thread.messages if m.round <= reply.round and (o := _ours_in(m))]
    if before and asked <= before[-1].unit_price:
        return False
    offered = move.offer.unit_price if move.offer else None
    return move.kind == "final_offer" or (offered is not None and offered >= asked)


def _asks_after_met(thread: Thread) -> int:
    """Return how often we asked for less after the supplier had met our price."""
    ours = {m.round: o.unit_price for m in thread.messages if (o := _ours_in(m))}
    theirs = {
        m.round: m.offer.unit_price
        for m in thread.messages
        if m.sender == Sender.SUPPLIER and m.offer
    }
    return sum(
        1
        for number, price in ours.items()
        if number + 1 in ours and number in theirs and ours[number + 1] < theirs[number] <= price
    )


def _ours_in(message: Message) -> Offer | None:
    """Return the offer of ours that a message carried, if any."""
    return message.offer if message.sender == Sender.VOLTWAY else None
