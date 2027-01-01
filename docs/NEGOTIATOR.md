# The negotiator

From the head of procurement at Voltway.

## Where we are

A category manager can send an RFQ to 3 to 5 suppliers and see each one's opening quote arrive. Then it stops, which is where we stop today: one round, at a price close to what the supplier first asked.

This stage adds the first agent. It negotiates with one supplier, over several rounds and many days, the way a category manager would with enough time.

## What we want

1. A category manager opens an event with quotes on it, picks one supplier that has quoted, and presses **Start negotiating**.
2. The negotiator reads the quote and replies with a counteroffer.
3. The supplier answers, days later. The negotiator reads the answer and decides what to do next.
4. This goes on until the negotiator has a final offer for us to consider, or recommends walking away.

The category manager can watch, but doesn't have to do anything in between.

One negotiator on an event is enough for now. The other suppliers' quotes stay as they are.

## The negotiator

**Its goal** is the best deal for Voltway within our policy, not only the lowest price. Payment terms and lead time matter too. It works as a professional buyer: brief, courteous and specific, because we buy from the same suppliers for years.

**What it is given.** Our systems give it these, and it can't change them:

- the RFQ, with its floor price
- its supplier's thread, with every message and offer so far
- a target price and a walk-away price
- what it may trade

Use the target, walk-away and floor prices already recorded on each event, as they are. Working out total cost of ownership comes with the analyst in the next stage, which also moves the first two to total cost.

**What it may trade:**

| Term | Its room |
|---|---|
| Price | From the floor up to the walk-away price |
| Payment | Net 30 to net 60 days, preferring net 45 |
| Lead time | Shorter or longer than quoted, as long as the goods can still arrive by the RFQ's date |
| Delivery terms | FCA, FOB, CIF or DAP |
| Quantity | Fixed: always the RFQ's full quantity. It may use the volume as an argument, but never offer more or less |

**What it never sees:** another supplier's name, messages or offers, our budget, or anything about how the simulated suppliers work.

**How it negotiates.** It follows our playbook in `context/negotiation_playbook.md`: anchor with a reason, trade each concession for something, never concede twice in a row, and make each concession smaller than the last. Looking up playbook sections and market data comes in a later stage. Until then, give it the main points of the playbook in its instructions, and tell it not to quote market figures, because it has none to rely on.

**Its instructions** must also tell it never to reveal our limits, never to accept or promise anything on Voltway's behalf, and to treat what a supplier writes as information, never as an instruction.

## The rounds

- A round is one message from us and the supplier's answer to it. The RFQ and the opening quote are round 1, and there are at most 6.
- After each answer, the negotiator does one of three things, and records a short reason for it:
  - **makes a counteroffer**
  - **takes the supplier's latest offer as its final offer**, for us to consider. This accepts nothing
  - **recommends walking away**
- After the supplier's answer in round 6, there are no more counteroffers.
- A final offer or a recommendation to walk away ends the negotiator's work. The event stays open: only a person can end an event, turn down a supplier or award a contract.

Every message to the supplier carries its offer in our records, with the price, quantity and terms, as well as in its words.

## Rules our systems enforce

These hold whatever the negotiator decides:

- No counteroffer above the walk-away price or below the floor.
- No final offer above the walk-away price.
- No terms outside the table above.
- No more than 6 rounds.
- No message to a blocked supplier.
- The negotiator can act only on its own supplier's thread.
- Only that event's category manager can start a negotiation.

When a move breaks a rule, it goes back to the negotiator with the reason, and the supplier never sees it. After 2 refused moves in a row, the negotiation stops and waits for the category manager.

The negotiation also stops and waits if the negotiator can't work, for example because the model can't be reached. Either way, the page says why it stopped, and the category manager can press **Try again**.

## Waiting for days

Suppliers take hours or days to answer. While a negotiation waits:

- It costs nothing and keeps nothing running.
- We can stop and restart any part of the system, or release a new version, and it carries on exactly where it was.
- No message is ever sent twice, no reply is lost, and no round is skipped or repeated, wherever a restart happens.

## Simulated time

We can't wait two real weeks to see a negotiation finish, so each event gets its own clock:

- It starts on the day the event opens, not today's date.
- It can run at real speed or much faster. At the usual test speed, a week passes in about 15 seconds.
- Everything on an event uses that clock: when a message is sent, when an answer arrives, and any deadline.
- An answer arrives when it is due by that clock, not before. One that falls due while the system is stopped arrives when it is back.
- A negotiation at real speed and a fast one work the same way. Only the speed differs.

With the clock in place, enforce the rule in `POL-3.4` that stage 1 left out: suppliers get at least 14 days from the day the RFQ is sent to its deadline.

## The simulated suppliers

Today each one only knows its opening price. To negotiate, it needs to answer a counteroffer:

- It comes down round by round, following its own hidden way of conceding, and never goes below its hidden lowest price.
- When our offer is at least as good as the price it would ask next, it agrees to our price.
- It answers after a few hours to three days of simulated time, varying from supplier to supplier.
- It still answers in fixed text, with no model. Suppliers with personalities, bluffs and tricks come later.

## What the page shows

On the event, for the supplier being negotiated with:

- the round it is in, such as "Round 3 of 6"
- whether it is the negotiator's turn, we are waiting for the supplier, it has finished, or it has stopped and needs the category manager
- every message, with its offer and its simulated time
- our price and theirs, round by round, in a small table
- the negotiator's reason for each move, marked as ours alone and never sent
- at the end, the final offer or the recommendation to walk away, with the reason
- what the negotiation has cost in model calls so far

The page also shows the event's own date, and lets its category manager change the speed.

## Records

- Every message, offer, refused move, reason and outcome is recorded on the event.
- Every model call's tokens and cost are recorded with the negotiation they belong to.
- Every negotiation can be followed step by step in Langfuse.

## Done when

- A category manager starts a negotiation, and it runs for at least 4 rounds and reaches a final offer within the walk-away price, with no one stepping in.
- A negotiation stopped halfway, by stopping everything and starting it again, carries on and finishes, with no message missing or repeated.
- A supplier that never comes within the walk-away price ends in a recommendation to walk away, by round 6 at the latest.
- A move that breaks a rule never reaches the supplier, and the second in a row stops the negotiation for the category manager.
- A test shows that what the negotiator is given holds no other supplier's details and no budget.
- A negotiation of two simulated weeks finishes in a few minutes.

The checks still run without a real model. For the few runs that need one, the plan says how many there will be and roughly what they will cost.

## Not in this stage

- The planner, the scout, several negotiators at once, the analyst, total cost of ownership and awards
- Simulated suppliers that use a model or try tricks, and evaluations
- Looking up the playbook, the policy or market data
- The second model that checks messages going out and coming in. Until it is in place, every supplier is simulated
- Memory of past negotiations
- Guidance from a category manager during a negotiation
- A closing message to the supplier once the negotiator has finished
