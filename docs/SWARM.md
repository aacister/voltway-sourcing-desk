# The award review

From Voltway's head of procurement. This builds on the pipeline in `docs/PIPELINE.md` and the evaluations in `docs/EVALS.md`. Nothing in the pipeline changes: the planner, the scout, the negotiators and the analyst work as they do today, and our systems still decide the order they work in.

## Why we want it

The analyst advises us on every award by itself. When the best offer is clear, that is enough. When two offers are close, it isn't: on one pair of offers 1.2% apart in total cost, it chose the second 5 times out of 8.

A category manager with a close call would walk down the hall. Finance would spot that the saving rests on a low defect rate and send them to the supplier risk team, who would send them to whoever knows the policy. Nobody plans that route in advance. Each person decides who should look next.

We want the same for a close award: a small **swarm** of specialists who hand the question to each other until they have a shared view. We also want to know whether it advises us better than the analyst alone, or only costs more.

## When a review runs

It runs after the analyst's recommendation, while the event waits for its award.

**Only when asked.** The event's category manager or the procurement director can press **Review this award** on any event that has a final offer and is waiting for its award.

We first had reviews start by themselves on close awards. The comparison below showed that they did no better there than asking the analyst 3 times, so we turned that off.

There is at most one review of an award. One that stopped can be tried again.

**A review never holds up an award.** A person can award, or end the event, at any point. A review still running then stops, and is recorded as not finished.

## The specialists

| Specialist | Judges | Works from |
|---|---|---|
| **Cost** | Whether the ranking would hold, and which costs it rests on | Each final offer's total cost, with every part and rate |
| **Supplier risk** | Whether the supplier will deliver what it promised | Each supplier's ratings, defect rate, risk score, late deliveries and rejected units |
| **Policy** | What the policy allows, and what it asks us to record | The policy sections on choosing suppliers, comparing and awarding |

Each sees the RFQ, which suppliers made final offers and at what price, the analyst's recommendation, and everything the review has said so far. Only the specialist named in the table sees what it works from, so they need each other.

None of them is given our budget, a price limit or a negotiator's private reasons. They may see every supplier's final offer, as the analyst does. **The negotiators never take part,** and nothing from a review reaches one.

## How they work together

- The cost specialist goes first. After that, **the specialists decide who goes next**, not our systems and not a manager agent.
- On its turn, a specialist says what it found, then does one of two things:
  - **hands over** to another specialist, with the question it wants answered
  - **concludes**, with the review's shared view
- A specialist can be asked more than once, and can disagree with one before it.

## What the review gives us

One short conclusion in plain English:

- whether it agrees with the analyst, and if not, the offer it prefers, or no award
- the reasons, with the figures and the policy sections behind them
- what would change its mind, such as a higher defect rate
- anything the specialists still disagree on, stated plainly rather than smoothed over

It is advice beside the analyst's recommendation. It doesn't change the recommendation, the ranking or any figure. A person still makes the award, and the rules on awards stay as they are.

## Rules our systems enforce

These hold whatever the specialists do:

- Nobody can conclude until every specialist has had a turn.
- A review has at most 8 turns. On the last, the specialist must conclude. If it can't, the review ends without a shared view and shows what was found.
- A review may spend at most 5 cents on model calls.
- Every figure must be one that the specialists were given, and every policy section must exist. A turn that breaks a rule goes back with the reason.
- After 3 failed tries at a turn, the review stops and says why, and the people who can ask for a review can press **Try again**. The award doesn't wait for it.
- No specialist can award, end an event, change a record or contact a supplier.

Like everything else, a review can be stopped and restarted at any point. It carries on from the last finished turn, and no turn is taken twice.

## What the page shows

On the event's page, beside the recommendation:

- **Review this award**, for the people who may ask for one
- the review as it happens, turn by turn: who spoke, what they found, who they handed over to and the question they asked. The specialist at work pulses gently, as the other agents do
- the route the review took, such as Cost → Supplier risk → Policy → Cost
- the conclusion, and whether it agrees with the analyst
- what the review cost

The whole review stays on the event afterwards, so that anyone can see how it reached its view. In Langfuse it is part of the event's session.

## Is it worth it?

Use the evaluations from the last stage to compare three ways of advising on the same awards:

1. the analyst alone, as today
2. the analyst asked 3 times, taking the answer it gives most often
3. the analyst with a review

All of them use the same model, so that we compare ways of working and not models. The second matters: if asking again does as well, we don't need a swarm.

| Measure | How |
|---|---|
| Consistency | How often the same offers get the same advice, over at least 8 tries |
| The right supplier | How often the advice matches the best total cost, as in goal 6 |
| Reasoning | The judge's grade, without knowing which way wrote it |
| Cost and time | For each award |

Include close calls, clear winners, and at least one award where the cheapest offer comes from a risky supplier. Advising against a cheap but risky offer can be right, so report those awards on their own.

The scoreboard shows the comparison. **Report it as it comes out.** If the swarm doesn't earn its cost, say so, and we will keep it only for when someone asks.

## Done when

- A review of a close award runs on real models when somebody asks for it, and ends with a conclusion that cites its figures and policy sections.
- Two reviews of different awards take different routes, which the specialists chose.
- A specialist that tries to conclude before everyone has had a turn is sent back.
- A review that would go on for ever ends at 8 turns.
- A test inspects everything each specialist is given, and finds no budget, no price limit and nothing that belongs only to another specialist, other than what was said in the review.
- An award made during a review goes through, and the review stops.
- A review stopped and restarted after any turn carries on, with no turn missing or repeated.
- The scoreboard compares the three ways on the same awards.

The checks still run without a real model. The plan says how many real runs there will be and roughly what they will cost.

## Not in this stage

- Changes to the pipeline, or a swarm anywhere else in it
- Specialists that negotiate, or that advise a negotiator
- Specialists that search the policy or look up market data. Until those servers are in place, our systems give each one what it needs
- Managers joining the specialists' discussion
- Reviews of an RFQ, a shortlist or a contract
