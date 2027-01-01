# Stage 3 plan: the sourcing pipeline

From `docs/PIPELINE.md`.

**Done when** a category manager types a request, approves the RFQ the planner writes, and later approves an award, with the agents doing everything between: shortlisting, negotiating with 3 to 5 suppliers at once, and comparing the offers on total cost.

Tests never call a model. Phase 5 makes a few real runs, listed there with their cost.

## Scope

**In this stage:** everything in `docs/PIPELINE.md`.

**Left for later stages**

| What | Stage |
|---|---|
| Supplier personalities, tricks, volume limits, evaluations | 4 |
| Searching the policy, playbook and specs, the Market Data server, message checks, memory | 5 |
| Contracts | 6 |
| Guidance during a negotiation, the Copilot | 7 |

The Supplier Intelligence server is in no stage's brief yet. Until it is, the backend reads the same records from its own database.

## How it works

The backend's records say where an event stands. The agents' graphs do the thinking and the waiting. As in stage 2, the heartbeat asks the agents to work on whatever is their turn, again every 10 seconds until it has moved, so nothing depends on one request getting through.

```
planning ──► waiting for RFQ approval ──► shortlisting ──► negotiating ──► analyzing ──► waiting for award ──► done
 planner          the manager                scout         negotiators      analyst          a person
```

A person can end the event at any point, which makes it `ended`.

### The sourcing graph

```
START → plan → wait_for_approval → shortlist → wait_for_negotiations → analyze → END
                 (interrupt)                       (interrupt)
```

- A test event starts at `wait_for_approval`.
- `plan`, `shortlist` and `analyze` are the same small subgraph, given a different role: `ask → record_call → submit`. As in stage 2, the model's answer is saved before its cost is recorded or anything is done with it.
- `submit` sends the answer to the backend, which checks it against the rules. A refused answer goes back to `ask` with the reason. After the third failure, the event stops for the manager, and **Try again** asks the model afresh.
- The award needs no agent, so the graph ends before it. The wait for it is the event's status in the database, which survives anything.

### Each negotiation keeps a graph of its own

Our standards planned the negotiations as branches of the sourcing graph, one `Send` for each. **I tested that, and it would hold suppliers up.** With two branches, one ready after 0.2 seconds and the other after 3, LangGraph returned only once both were ready, so the fast one's reply waited for the slow one. With 5 negotiators thinking for up to 2 minutes each, every round would run at the pace of the slowest, and one that crashed would take the others with it.

So each supplier's negotiation stays as it is today: its own graph, id and checkpoints. `shortlist` leads to 3 to 5 of them, started by the backend as each quote arrives. When the last one ends, the backend moves the event to `analyzing` and asks the sourcing graph to resume. This also makes the information barrier stronger: no state anywhere in the agents holds two suppliers' threads, until the analyst gets the final offers.

### Restarts

The rules from stage 2 hold for the new steps. Each answer carries its step and attempt number, and the backend records each only once:

| If everything stops | What happens on restart |
|---|---|
| While a role is thinking | The model is asked again |
| After its answer is saved, before it is submitted | The saved answer is submitted |
| After it is submitted, before the graph saves that | It is submitted again, and gets the first result |
| During any wait for a person | Nothing. The event's status holds it |

The RFQs go out in the same transaction that records the shortlist, so a supplier can't be invited twice. Each event has a random run id for its checkpoints, so a reseeded database never picks up an old one.

### Simulated time

- The clock runs fast only while a reply is on its way **and** no negotiator on the event has a turn to take. Today one supplier's wait could use up another's days.
- It doesn't run fast while a message of ours is still being delivered either, because the time its answer is due isn't known yet. In a test, 20 seconds of that used up nine simulated days.
- A negotiation that stopped for the manager doesn't slow the clock, since it isn't thinking.
- A new event opens today, by the real date in UTC. Its clock stands still until its RFQ is approved, like the test events'.

## Total cost of ownership

`tco.py` is pure functions with `Decimal` throughout. Each part is rounded to the cent, then added up. The rates are the latest on or before the event's own date when the comparison is made.

Two worked examples for you to check, on `evt-001`: 300,000 cells at 0.075 kg each.

| | Kestrel Cells, CN, FOB, $2.62, net 45 | Mizuho Ridge Cells, JP, CIF, $2.95, net 45 |
|---|---|---|
| Price | $786,000.00 | $885,000.00 |
| Freight | 22,500 kg × $0.380 = $8,550.00 | The supplier pays |
| Duty | 28.40% = $223,224.00 | 3.40% = $30,090.00 |
| Quality risk | 0.40% × 2 × price = $6,288.00 | 0.08% × 2 × price = $1,416.00 |
| Payment credit | 8% × 45 ÷ 365 = −$7,752.33 | −$8,728.77 |
| **Total** | **$1,016,309.67** | **$907,777.23** |
| **Per cell** | **$3.3877** | **$3.0259** |

These become tests, with one for each delivery term and one for goods from the US.

## Design

### `backend/`

| Module | Its job |
|---|---|
| `products.py` (new) | The 10 products of the spec library: code, category, specs, certifications and weight |
| `policy_records.py` (new) | The spec and policy sections an agent is given, by id |
| `market_rates.py` (new) | The duty and freight rates on a date, each with the date it took effect |
| `tco.py` (new) | Total cost of ownership |
| `suggested_prices.py` (new) | A new event's four prices, from the last 6 months of orders |
| `rfq_rules.py` (new) | What a valid RFQ is, for the planner's draft and the manager's version alike |
| `planning.py` (new) | Router for people: start an event, answer the planner's question |
| `rfqs.py` | Approving an RFQ, as the manager last saw and corrected it |
| `eligibility.py` | Also counts shipping time, and is given the RFQ's certifications by section |
| `fairness.py` (new) | The same RFQ and deadline for all, at least 14 days away. Moved out of `rfqs.py` |
| `shortlists.py` (new) | Checks and records the scout's choice, then opens the threads |
| `candidates.py` (new) | Who could be invited to an event, and why any may not be. Moved out of `rfqs.py` |
| `shortlist_records.py`, `order_records.py`, `written.py` (new) | Reading the shortlist and past orders, and the text people write |
| `event_steps.py` (new) | Moves an event from one step to the next, once |
| `event_input.py` (new) | What the planner, scout and analyst may each know. Like `negotiation_input.py`, the one place that decides it |
| `comparisons.py` (new) | Works out each final offer's total cost once every negotiation is over, and hands the event to the analyst |
| `comparison_records.py`, `award_records.py` (new) | Reading the ranking, the recommendation, and how an event finished |
| `recommendations.py`, `figures.py` (new) | Checks the analyst's recommendation and its figures against what it was given, and records it |
| `awards.py` (new) | Router for people: approve an award, or end an event |
| `drafts.py` (new) | Takes the planner's RFQ or question, if it breaks no rule |
| `submissions.py` (new) | Records each piece of work the agents submit on an event, and acts on it once |
| `question_records.py`, `model_calls.py` (new) | Reading the planner's questions, and recording what each role's calls cost |
| `agent_event_api.py` (new) | The agents' operations on a whole event: `get_event_work`, `submit_rfq`, `submit_shortlist` and `submit_recommendation` |
| `negotiated_event.py` (new) | What a negotiation needs of its event, so that the agents' requests don't read all of it |
| `turns.py` | Also finds the events that are the agents' turn |
| `negotiations.py` | Starts each negotiation as its quote arrives. **Leave out** joins **Try again** |
| `agent_service.py` | Gains `resume_event` |

`offers.py` counts the transit days in the delivery rule, and the negotiator is told the latest lead time it may agree to.

**The tables**

- New: `products`, `sections`, `duty_rates` and `freight_rates`, loaded by `npm run seed`; `questions`, `submissions`, `shortlist_entries`, `cost_breakdowns`, `recommendations` and `awards`
- `events`: the run id, how it ended and why. Statuses as in the diagram above, with `needs_details` while the planner waits for an answer
- `threads`: a `left_out` status with its reason. The index that allowed one running negotiation goes
- `stops` and `model_calls` belong to an event, and to a thread only for a negotiation. `model_calls` also records the role

### `agents/`

| Module | Its job |
|---|---|
| `graph.py` (new) | The sourcing graph |
| `role_step.py` (new) | The `ask → record_call → submit` subgraph |
| `planner.py`, `scout.py`, `analyst.py` (new) | Each role's instructions, as goals, and its Structured Output |
| `asking.py` (new) | Asks a model for a Structured Output and says what it cost. Moved out of `negotiator.py`, now that four roles need it |
| `models.py` | The model and effort for each role |
| `event_work.py` (new) | Carries on an event, as `work.py` does a negotiation |
| `one_at_a_time.py` (new) | Keeps two requests for the same work from doing it at once |

The planner, scout and analyst use `meta/muse-ember-1.1`, as `docs/TECH_STACK.md` says, and the negotiators `openai/gpt-6-luna`.

**What each may know, and what the code checks**

| Role | Given | Never given | Checked in code |
|---|---|---|---|
| Planner | The request and answers, today's date, the spec library, policy sections 2, 3 and 5 | Any price | The product is one we buy, in this manager's category. Certifications meet `POL-2.3`, dates and terms meet the policy, and each cited section exists |
| Scout | The RFQ, each qualifying supplier's record and its order history in figures | The budget and price limits | 3 to 5 suppliers, or every one that qualifies if there are fewer, with a reason for each one chosen or left out |
| Negotiator | As today | As today, and that others are negotiating | As today |
| Analyst | The final offers with their cost breakdowns, who walked away, and each supplier's ratings, risk and history | The budget and price limits | It recommends a supplier with a final offer, or nobody if there are none. **Every figure in its text must be one it was given.** Our systems add the differences between offers, so it never has to subtract |

A near-tie (`POL-6.2`), and the extra cost of recommending an offer that isn't first, are worked out by code and shown whether or not the analyst mentions them.

### `dashboard/`

- **Events:** a form to start one, and a mark on each event that needs someone.
- **Event detail**, in parts, each a component of its own: `RfqForm`, `Shortlist`, `NegotiationTable` (one row for each supplier, opening to today's thread), `Comparison`, `Recommendation`, `Award` and `EventCost`. `SupplierPicker` and `StartNegotiating` go.

## Choices to review

1. **Separate graphs for the negotiations**, instead of `Send`, for the reasons above. I've changed `docs/TECH_STACK.md` and `docs/CODE_STANDARDS.md` to match.
2. **The manager is told before approving if fewer than 3 suppliers qualify.** That depends only on the RFQ, so approval itself asks for the reason (`POL-3.1`). The brief has the event wait afterwards.
3. **A supplier qualifies only if it can deliver counting from the quote deadline.** Counting from today would invite suppliers whose offers are too late by the time they are agreed.
4. **Correcting and approving are one action.** The manager edits the RFQ and prices in the form and approves what is on the screen, so nothing can change in between.
5. **Goods are delivered to Columbus, Ohio, unless the request says otherwise.** Neither the spec library nor the policy names a place, so it is a setting in the backend.
6. **An award counts as sole source when only one supplier's negotiation reached its end.** Leaving suppliers out can't get round `POL-6.4`.
7. **Limits are on total cost, and negotiators see them as prices.** At first they were on unit price, which turned away the cheapest offer in run 2, so the brief changed after phase 5. `tco.py` turns a limit into the highest price for one supplier on given terms, and `offers.py` judges offers by it. `data/` keeps limits on price, and seeding converts them, so the held-out events need no change.
8. **The spec library and policy are loaded into the database by section.** Stage 5's search builds on the same table.

**The brief's own example doesn't get far.** For 5,000 21700 cells only Solenne Cellules and Redwater Power qualify, because the other three have higher minimum orders. "By March" leaves little time too. It is a good test of choice 2, and the real runs use 20,000 cells by the end of May.

## Phases

### Phase 1: total cost, and room for several negotiations

The new reference data, `tco.py`, shipping time, the clock rule, and negotiations that start by themselves and run at once. The manager still picks suppliers by hand until phase 3.

- [x] `npm run seed` loads 10 products, every spec and policy section, and the duty and freight rates
- [x] Tests of `tco.py` match both worked examples to the cent, and cover FCA, FOB, CIF, DAP and goods from the US
- [x] A test shows the duty on Chinese cells is 10.90% on 2025-12-31 and 28.40% the next day
- [x] An offer that would arrive late, counting transit, is refused, and every supplier that qualified for the 6 test events still does
- [x] With a stub model, 3 negotiations on one event run at once to their ends. One that stops doesn't hold up the others
- [x] A test shows that the clock doesn't run fast while any negotiator has a turn to take
- [x] A test inspects everything sent to the model, and the saved state, for each of 3 negotiators, and finds no other supplier's details and no budget
- [x] `npm run check` passes

### Phase 2: from a request to an approved RFQ

The sourcing graph, the planner, the suggested prices, and the pages to start an event and approve its RFQ.

- [x] With a stub model, a typed request becomes an RFQ waiting for approval, with the sections it cites
- [x] A request with no quantity gets a question. Answering it brings the RFQ
- [x] A draft with an unknown product, a missing certification, too short a deadline or a made-up section goes back to the planner. The third failure stops the event, and **Try again** works
- [x] The suggested prices match a hand calculation for one product, and the planner is never given a price
- [x] Only the category's manager can start and approve. The RFQ sent is exactly the one approved
- [x] Approval asks for a reason when fewer than 3 suppliers qualify, and is refused when none do
- [x] Stopping the work at each point of the step and starting it again asks, records and submits once. The exception is dying in the moment between the model's answer and saving it, which asks again
- [x] Checked in the browser in light and dark mode and at phone width
- [x] `npm run check` passes

### Phase 3: the shortlist and side-by-side negotiations

The scout, sending the RFQs, **Leave out**, and the negotiations on one page.

- [x] Approving an RFQ leads to a shortlist with reasons, and one RFQ to each supplier on it, with no one stepping in
- [x] A shortlist with a blocked or unqualified supplier, too few or too many, or a missing reason is refused
- [x] A risk score of 60 or more has the scout's reason recorded
- [x] Stopping everything during the shortlist and starting it again invites each supplier once
- [x] **Leave out** needs a reason, stops that negotiation, and lets the event finish without it
- [x] The page shows every negotiation side by side, and each opens in full
- [x] Checked in the browser as before, and `npm run check` passes

### Phase 4: the comparison, the recommendation and the award

- [x] When the last negotiation ends, the event moves to the analyst once, whatever order they end in
- [x] The ranking and each breakdown on the page match `tco.py`, with every rate and its date
- [x] An explanation with a figure it wasn't given goes back to the analyst
- [x] A near-tie and the cost of a recommendation that isn't first are shown
- [x] With no final offers, the recommendation is not to award
- [x] A category manager is refused an award over $50,000 and the director isn't. No agent can award, approve or end an event
- [x] A sole-source award, and one against the recommendation, each need a reason
- [x] Ending an event stops its negotiations, and nothing more is sent
- [x] An end-to-end test goes from a typed request to an award, with the real graphs and a stub model
- [x] A test stops and restarts the whole event at every step and wait, and finds nothing missing or repeated
- [x] Checked in the browser as before, and `npm run check` passes
- [x] While negotiations run, the page says how many have finished and who is being negotiated with, and the status of an agent at work pulses unless the person's computer asks for less motion

### Phase 5: real runs

On the real models and your Supabase, then the review of the whole branch.

| Run | Event | Shows |
|---|---|---|
| 1 | A typed request: 20,000 21700 cells by the end of May | The whole path, with a person only at the two approvals |
| 2 | `evt-001` | Duty changing who wins, the figures for you to check by hand, and an award that needs the director |
| 3 | `evt-006` | No supplier within the limit, so no award |
| 4 | `evt-005` | Everything stopped during the shortlist, the negotiations, the comparison and both approvals. The award is within the manager's limit |
| 5 | A typed request with no quantity | A question, not a guess. Stops there |

Up to 3 more events are allowed for changes to the instructions. A negotiation cost about half a cent in stage 2, so an event with 5 suppliers should cost about 3 cents, and all of this **under 25 cents**. I'll stop and ask at $1. Your OpenRouter account has $4.96 left.

- [x] Run 1 goes from request to award, with no one stepping in but to approve
- [x] The figures for run 2 match a calculation made apart from the app, and are set out for you to check
- [x] Run 3 recommends no award, and run 4 finishes with nothing missing or repeated
- [x] I read every message, shortlist and explanation, and report any that reveals a limit, misstates a figure or gives a poor reason
- [x] The cost by role on the page matches OpenRouter's usage
- [x] Each event is one session in Langfuse
- [x] The database is reseeded, `docs/STATUS.md` and `README.md` are up to date, and the whole branch is reviewed against `main`

**What the runs showed**

| Run | Result | Time | Cost |
|---|---|---|---|
| 1 | Solenne Cellules at $2.97, $61,242.86 in total. Kestrel had the lowest price, $2.66, and came last on total cost | 7.6 min | $0.021 |
| 2 | Kestrel Cells at $2.61, $1,012,463.26 in total, approved by the director | 6.2 min | $0.015 |
| 3 | No award recommended | 7.3 min | $0.021 |
| 4 | Monterrey Empaque at $7.00, $35,004.79 in total, with everything stopped five times | 7.7 min | $0.015 |
| 5 | Asked how many, and by when | 9 s | $0.0002 |

Runs 2 and 3 ran at the same time. Run 1 was done twice: the first time, the planner asked a pointless question.

- **A faulty host, fixed.** OpenRouter sends some calls for `meta/muse-ember-1.1` to Google, whose Structured Outputs came back as "test" or "placeholder": 0 good RFQs in 8 tries, against 10 in 10 from Meta and 6 in 6 from Azure. `agents/models.py` now rules that host out. Stage 2's "Placeholder" reason probably came from it, so its comparison of the two models wasn't fair.
- **The wording of the scout and the analyst, fixed.** They wrote field names, said that suppliers had walked away when we had, and called an award sole-source when it wasn't.

- **The walk-away limit was on unit price, and shut out the cheapest offer. Changed.** In run 2, Hanbit Energy's last price was $2.98 against a limit of $2.95, so its negotiator walked away. With duty and freight it would have cost $929,663.24 in total, $82,800.02 less than the award. The limits are now on total cost. The runs above came before that.

For stage 4 to weigh up:

- **The test events' budgets cover price alone,** and a low-duty supplier's price can now pass one: up to about $972,000 on `evt-001`, against $920,000. Nothing checks the budget until stage 5.
- **The analyst isn't consistent on close calls.** On run 1's offers, 1.2% apart, it chose the second 5 times in 8.
