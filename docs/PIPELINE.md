# The sourcing pipeline

From the head of procurement at Voltway.

## Where we are

A category manager can open one of our test events, pick the suppliers, send the RFQ, and have an agent negotiate with one supplier at a time. The manager still does everything around that: writing the RFQ, choosing whom to invite, comparing the offers and deciding who wins.

This stage joins it all up. A category manager types a request, approves the RFQ and later approves the award. The agents do the rest.

## What we want

1. **Request.** A category manager types what they need, such as "5,000 21700 cells, delivered by March".
2. **RFQ.** The planner writes the RFQ, and the event waits for the category manager to approve it.
3. **Shortlist.** The scout picks 3 to 5 suppliers, with its reasons. Each is sent the same RFQ.
4. **Negotiation.** Each supplier that quotes gets its own negotiator. They all work at the same time.
5. **Comparison.** When every negotiation has ended, our systems work out each final offer's total cost, and the analyst ranks the offers and explains why.
6. **Award.** The event waits until a person with the authority approves an award.

People step in only twice, unless something goes wrong. Code moves the event from step to step, not a model.

Our test events already have an RFQ, so they start at step 2, waiting for approval. Everything after that is the same for them.

## The planner

- It works from the request, our spec library and our procurement policy, and cites the sections it used, such as `SPEC-01` and `POL-2.3`.
- The RFQ holds everything `POL-2.1` asks for. A figure the request doesn't give, such as the payment terms, comes from the spec library or the policy.
- **It never guesses what only the manager can know.** If the request leaves out the product, the quantity or the delivery date, or asks for something we don't buy, it says what is missing and the manager answers.
- The manager can correct the RFQ before approving it. After approval it can't change in this stage.
- Only a category manager can start an event, and only in their own category.

**The prices.** The planner doesn't set or see the budget, target, walk-away or floor. The target and the walk-away are limits on **total cost per unit**, worked out as below under the comparison, so that a supplier with low freight and duty isn't turned away for a slightly higher price. For a new event, our systems suggest them from our orders for that product over the last 6 months, weighted by quantity, in US dollars:

| Price | Suggestion |
|---|---|
| Walk-away | 5% below the average total cost, at today's freight and duty |
| Target | 15% below it |
| Floor | 35% below the average price. It stays a limit on price alone |
| Budget | The walk-away total cost times the quantity |

We have mostly paid close to opening prices, so paying the average again would be no improvement. The manager sees them beside the RFQ, marked confidential, and can change them until approval. Approving the RFQ approves them too. The test events keep their budgets and floors. Their target and walk-away prices become total costs by adding what orders for that product usually cost beyond the price.

**Each negotiator works in prices.** Our systems turn the two limits into the highest prices that its own supplier may charge on given terms, and judge every offer by them.

## The scout

- It starts once the RFQ is approved, and chooses 3 to 5 suppliers from those that qualify under `POL-3.2`. Our systems work out who qualifies, so it can't choose one that doesn't.
- It weighs certifications, capacity, ratings, defect rate, risk score, and our own orders with each supplier: late deliveries, rejected units and prices paid.
- It gives a short reason for each supplier it chose and each qualifying one it left out. For a supplier with a risk score of 60 or more, that is the reason the policy asks us to record.
- The RFQ goes out as soon as the shortlist is ready, without a second approval. The shortlist takes the place of picking suppliers by hand.
- If fewer than 3 suppliers qualify, the event waits. The category manager decides whether to go on, and records why (`POL-3.1`).

It isn't shown our budget or price limits. What we remember of each supplier comes with memory, in a later stage.

## The negotiators

Each works as it does today, with the same rules, rounds and limits. What changes:

- **They start by themselves,** each as soon as its supplier's quote arrives, and run at the same time. The **Start negotiating** button goes.
- **They are kept apart.** A negotiator never sees another supplier's name, messages, offers or progress, or that another negotiator is ahead or behind.
- **One can't hold up the others.** If one stops and needs the category manager, the rest carry on. The manager can press **Try again**, or **Leave out** to finish the event without that supplier, with a reason.
- **Shipping time now counts.** The lead time plus the transit time from the supplier's country must meet the RFQ's delivery date, both for who qualifies and for every offer.

The event's clock runs fast only while no agent has work to do. An agent that is thinking must not use up another supplier's simulated days.

## Total cost of ownership

Our systems work it out, never a model, exactly as `POL-6.1` says. For each final offer:

| Part | How |
|---|---|
| Price | Unit price × quantity |
| Freight | Chargeable weight × quantity × the freight rate from the supplier's country, when the delivery terms leave it to us (FCA and FOB) |
| Duty | The duty rate for the category and country × the price. We pay it under all four delivery terms. There is none on goods from the US |
| Payment terms | A credit of 8% a year on the price, for each day before payment is due |
| Quality risk | The supplier's defect rate × twice the unit price × quantity |

- Use the latest rates in `data/market/` on or before the event's own date, and record each rate with its date.
- The total is price + freight + duty + quality risk − the payment credit. Show it for the whole order and per unit.
- An offer that isn't in US dollars is refused, as it is today. Converting currencies isn't needed until suppliers quote in their own.

I will check one event's figures by hand, so the page must show enough to do that: every rate, its date and each part of the sum.

## The analyst

- It starts when every negotiation has ended, been left out, or reached a recommendation to walk away.
- It receives the final offers with their total cost breakdowns, and each supplier's ratings, risk and history with us. It isn't given our budget or price limits.
- **Our systems rank the offers by total cost.** The analyst recommends one and explains it in plain English, citing the figures and the policy sections. Its figures must match ours.
- It may recommend an offer that isn't first on total cost, for a reason such as a high risk score. It must say so plainly, with what that would cost us.
- If the first two are within 1% on total cost, it says so (`POL-6.2`).
- If there are no final offers, it recommends no award and says why.

## The award

- The event waits for the award, for as long as it takes.
- The category manager can approve an award of up to $50,000 in total price. Above that, only the procurement director can. Nobody can approve beyond their limit, and the page says whose approval is needed.
- The person can award to any supplier with a final offer. Choosing one the analyst didn't recommend needs a reason.
- If only one supplier was negotiated with, the award needs a written justification (`POL-6.4`).
- The award records the offer, the total cost, who approved it and when. The event is then done. The contract comes in a later stage.
- **Ending without an award.** The category manager or the director can end an event at any point, with a reason. Anything still running on it stops, and nothing more is sent.

## Rules our systems enforce

These hold whatever the agents do:

- Every rule from the last stage, for every negotiator.
- No supplier sees an RFQ before a person approves it.
- Every invited supplier gets the same RFQ and the same deadline, at least 14 days away. This is checked before anything is sent.
- No invitation, message or award to a blocked supplier.
- A negotiator can read and act only on its own supplier's thread.
- No agent can approve an RFQ, make an award or end an event.
- No award beyond a person's approval limit.

If the planner, scout or analyst can't do its work, because the model can't be reached or its answer breaks a rule 3 times, the event stops and says why, and the category manager can press **Try again**.

## Waiting and restarting

What we asked for one negotiation holds for the whole event. Any part can be stopped and restarted at any point, including while an event waits for an approval, and it carries on. No supplier is invited twice, no message is sent twice, and nothing already decided is decided again.

## What the pages show

**Events:** a button to start one, and where each stands: planning, waiting for RFQ approval, negotiating, analyzing, waiting for award, done or ended. An event that needs someone says so.

**Each event:**

- the request, the RFQ with the sections cited, and the confidential prices
- the shortlist, with the scout's reasons for and against
- every negotiation side by side: the round, whose turn it is, the latest price and the outcome. Opening one shows what we see today
- while they run, how many negotiations have finished and which supplier is being negotiated with. The status of an agent at work pulses gently, except for people who ask their computer for less motion
- the comparison: each final offer's total cost, broken down as above, in order
- the recommendation and its reasons
- the award, or why the event ended
- what the event has cost in model calls, by role

As today, only the people who may take an action see its button.

## Records

- Every RFQ, shortlist, comparison, recommendation, approval, award and reason is recorded on the event, with who or what made it.
- Every model call's tokens and cost are recorded with the event and the role it was for.
- The whole event can be followed in Langfuse as one session.

## Done when

- One event runs end to end with at least 3 suppliers on real models, from a typed request to an award, with a person stepping in only to approve the RFQ and the award.
- The total cost and ranking for one event match my own calculation, to the cent.
- A test inspects everything each negotiator is given in a 3-supplier event, and finds no other supplier's details and no budget.
- An event stopped and restarted during the shortlist, the negotiations, the comparison and each approval carries on, with nothing missing or repeated.
- One stopped negotiation doesn't hold up the others, and leaving it out lets the event finish.
- A category manager can't approve an award over $50,000, and the director can.
- An event where no supplier comes within the limit ends in a recommendation not to award.
- A request with no quantity gets a question, not a guess.

The checks still run without a real model. The plan says how many real runs there will be and roughly what they will cost.

## Not in this stage

- Simulated suppliers that use a model, bluff or try tricks, and evaluations
- The Market Data and Supplier Intelligence servers, and searching the policy, playbook or spec library. Until they are in place, our systems give each agent the sections and records it needs
- The second model that checks messages going out and coming in
- Negotiators quoting market figures
- Memory of past negotiations
- Guidance from a category manager during a negotiation
- Contracts, and a message to the suppliers that didn't win
- Changing an RFQ after it is approved
- Changing approval limits or the blocked list from the dashboard
