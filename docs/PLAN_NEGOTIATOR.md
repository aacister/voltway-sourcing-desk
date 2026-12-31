# Stage 2 plan: the negotiator

From `docs/NEGOTIATOR.md`.

**Done when** a category manager starts a negotiation with a supplier that has quoted, it runs over several rounds by itself, survives everything being stopped halfway, and ends in a final offer or a recommendation to walk away.

This is the first stage that calls a model. Tests never do. Phase 5 makes a few real runs, listed there with their cost.

## Scope

**In this stage:** everything in `docs/NEGOTIATOR.md`.

**Left for later stages**

| What | Stage |
|---|---|
| Planner, scout, several negotiators at once, analyst, total cost, awards | 3 |
| Supplier personalities, tricks, volume limits, evaluations | 4 |
| Playbook search, market data, `check_outgoing`, `screen_incoming`, quarantine, memory, the Gateway | 5 |
| Guidance from a category manager during a negotiation | 7 |

## How it works

```
                    resume_thread                         deliver_message
              ┌───────────────────────┐             ┌────────────────────────┐
              ▼                       │             │                        ▼
        Buyer agents ─── moves ──► Backend ◄── signed reply, with its due time ── Supplier Sim
              │                       ▲
         checkpoints             polls the event
         in Postgres                  │
                                  Dashboard
```

1. The manager presses **Start negotiating**. The backend gives the negotiation an id, marks it as the negotiator's turn, and asks the agents to work on it.
2. The agents fetch what the negotiator may know, call the model, and save its decision in a checkpoint.
3. They send the move to the backend. It checks the rules, records the move, and delivers a counteroffer to the supplier.
4. The graph pauses at an `interrupt()`. Nothing of it stays in memory.
5. The Sim answers at once in real time, with the simulated time its reply is due. The backend holds the reply until the event's clock gets there.
6. When the reply falls due, the backend releases it and asks the agents to resume. Back to step 2, until the negotiator finishes or stops.

### The negotiation graph

```
START → respond → record_call → make_move ─┬─ counteroffer sent ──► wait_for_reply (interrupt) ──► respond
                                           ├─ refused once ───────► respond, with the reason
                                           ├─ refused twice ──────► wait_for_manager (interrupt) ► respond
                                           └─ final offer or walk away ► END
```

`respond` only decides, so the model's answer is saved before its cost is recorded or anything leaves. After an answer that isn't a move, `record_call` goes back to `respond`, and after the third in a row, or when the model can't be reached, the negotiation stops for the manager. Code chooses every edge.

### Surviving a restart

LangGraph runs a node again if the process died inside it. I confirmed this by killing a small test graph in the middle of a node: the node before it didn't run again, and the interrupted one did. So every step that has an effect must be safe to repeat.

| If everything stops | What happens on restart |
|---|---|
| While the model is thinking | The model is asked again. Nothing had been sent. The first call's cost, if OpenRouter charged for it, shows only in OpenRouter |
| After the decision, before it is sent | The saved decision is sent |
| After it is sent, before the graph saves that | It is sent again with the same round and attempt. The backend finds its record of it and returns the first result |
| While waiting for the supplier | The reply is held in the database, and released when it is due |
| Before the supplier's reply reaches us | The message is delivered again with the same id, and only one reply per round is recorded |
| After a reply is released, before the agents hear | The backend asks the agents again |

One loop in the backend, `heartbeat.py`, does all the catching up. Each second it:

- releases the replies that are due
- delivers again any message with no reply after 30 real seconds
- asks the agents to work on any thread that is the negotiator's turn, again every 10 real seconds until they have moved

The agents make a repeated request harmless. They ignore one for a negotiation they are already working on, and they first check that it is the negotiator's turn, and resume a wait only with the reply to the round it is waiting for. The same test showed why that matters: LangGraph accepts a second resume, and would treat it as the next round's answer.

Two copies of the agents may overlap for a moment, as when a new version starts. Only one move for each attempt counts, and the backend, not the checkpoint, says which round it is, so the other copy's checkpoint can't hold the negotiation up.

### Simulated time

`clock.py` works out an event's time from three saved values: a simulated time, the real time it was saved, and the speed.

- **Before the RFQ is approved,** the clock stands still at 09:00 on the day the event opens. Every event allows exactly 14 days to quote, so a running clock would make each one unusable within seconds.
- **While a reply is on its way,** it runs at the event's speed, but never past the time that reply is due.
- **At any other time,** it runs at real speed.

The last two rules matter at test speed, where 30 seconds of the model thinking would be two simulated weeks, and an hour with the system switched off nearly five years. At real speed they change nothing, so both speeds use the same code. At test speed, an RFQ delivered a moment after the others can bring a quote that is already overdue. It is let in at once, with the time it was due.

The two speeds are **Real time** and **A week in 15 seconds** (40,320 times), which is the default.

## Design

### `backend/`

New modules:

| Module | Its job | Uses |
|---|---|---|
| `event_clock.py` | Reads and moves an event's saved clock, and changes its speed | `clock`, `tables`, `thread_records` |
| `heartbeat.py` | The loop above. `beat(engine)` is one pass, which tests call directly | `replies`, `delivery`, `turns` |
| `turns.py` | Finds the threads that are the negotiator's turn, and asks the agents to work on them | `agent_service` |
| `delivery.py` | Delivers messages to suppliers, and finds those to deliver again. Moved out of `threads.py` | `supplier_service` |
| `replies.py` | Router: the supplier's webhook. Holds each reply and releases it when due. Moved out of `threads.py` | `webhook`, `event_clock` |
| `api_key.py` | The dependency that checks `X-API-Key` with `secrets.compare_digest` | |
| `negotiation_input.py` | Builds everything a negotiator may know. The one place that decides it | `event_records`, `thread_records` |
| `offers.py` | Pure rules on an offer, ours or a supplier's, each refusal naming its policy section | `refusal` |
| `refusal.py` | A reason and its policy section. Moved out of `eligibility.py`, now that offers need it too | |
| `negotiation_records.py` | Each negotiation as people follow it: its moves, why it stopped and its cost. Kept apart from the threads, which feed the negotiator's input | `tables`, `thread_records` |
| `moves.py` | Checks, records and carries out a move, once | `offers`, `tables` |
| `event_lock.py` | Holds an event, so that changes to it happen one at a time | `tables` |
| `negotiations.py` | Router for people: start a negotiation, try again. The heartbeat then asks the agents | `tables` |
| `agent_api.py` | Router for the agents, all behind the key | `negotiation_input`, `moves`, `delivery` |
| `agent_service.py` | `resume_thread`, the one way to the agents | `runtime_calls` |

`clock.py` gains the pure function for simulated time. `rfqs.py` gains the 14-day rule (`POL-3.4`), and `events.py` the operation that changes the speed. `threads.py` keeps opening threads and sending a message again, which now shows only for one that hasn't arrived, since the heartbeat handles the rest.

**The agents' operations**, each naming its negotiation by the random id, so that an old checkpoint can't act on a new negotiation after a reseed:

| Operation | Does |
|---|---|
| `get_negotiation` | Returns the negotiator's input |
| `make_move` | Records a counteroffer, final offer or walk-away with its reason. Refuses one that breaks a rule with a 422, records the refusal, and stops the negotiation at the second in a row |
| `record_stop` | Stops a negotiation that can't carry on in a round, such as when the model fails |
| `record_model_call` | Records a call's model, tokens and cost, once for each call id |

**The tables**

- `events`: the clock's two times and its speed
- `threads`: the negotiation's id, who started it, and when the agents were last asked to work on it. An index allows one running negotiation on an event. New statuses: `negotiating`, `final_offer`, `walk_away` and `needs_manager`
- `messages`: the round, unique with the thread and sender, and the real time of our last try to deliver it. A supplier's reply counts as not delivered until the event's clock reaches it
- `moves` (new): each decision with its reason, offer and any refusal, unique by thread, round and attempt
- `stops` (new): why and when a negotiation stopped, each time
- `model_calls` (new): model, tokens and cost, by thread

### `agents/` (new)

| Module | Its job | Uses |
|---|---|---|
| `entrypoint.py` | The AgentCore app on port 8080. Takes `resume_thread`, answers at once, and hands over to `work.py` | `work` |
| `work.py` | Starts, continues or resumes one negotiation from its checkpoint. Records a stop if the work fails | `negotiation`, `checkpoints`, `api`, `tracing` |
| `negotiation.py` | The graph above: its state, nodes and edges | `negotiator`, `api` |
| `negotiator.py` | The role: its instructions, its Structured Output, and the message built from its input | `models` |
| `models.py` | OpenRouter's address, the negotiator's model and `MODEL_NAME`, and what each call used | |
| `api.py`, `connection.py` | The backend's agent operations, on one client with the key | |
| `checkpoints.py` | `PostgresSaver` on a pool of 4, or `SqliteSaver` when `DATABASE_URL` is blank | |
| `tracing.py` | Langfuse's callback, one session for each event. Off when its keys aren't set | |

**What the model returns:** a move (counteroffer, final offer or walk away), a private reason and, for a counteroffer, the message text, unit price, payment days, lead time and delivery terms. Code adds the quantity and currency, which can't change.

**The state** holds the thread, the round, the last decision, the refusals in a row and the attempt number. The conversation is read from the backend at each round, so there is one copy of it.

**`windows_wmi.py`**, at the root, is imported by the backend, the agents and the Supplier Sim. Python 3.12 can crash when it asks Windows' WMI service about the computer, which many libraries set off, and this makes it find out another way. It does nothing on Linux, but each deployed package must include it. `watchfiles.env` does the same for the reloader behind `npm run dev`.

**Tests of the parts together** are in `tests/`: the real graph, backend and Supplier Sim, with a stand-in for OpenRouter. `agents/tests/` never imports the backend. The end-to-end tests run the same agents from `e2e/agents.py`, with the same stand-in.

### `supplier_sim/`

- `concession.py`: the price for each round, from the persona's `concession_curve`. The opening quote is round 1.
- `scripted.py`: agrees to our price when it is at least as good as its next price, and otherwise asks that next price. Offered more than it last asked, it takes it. It keeps its own lead time and delivery terms, and accepts our payment days up to 15 beyond its usual ones.
- `timing.py` (new): 4 to 72 simulated hours, worked out from the supplier and round, so a run can be repeated.

### `dashboard/`

- `components/EventClock.tsx`: the event's date and speed
- `components/Negotiation.tsx`: the round, whose turn it is, the outcome, the cost, and **Start negotiating** and **Try again**
- `components/PriceTable.tsx`: our price and theirs by round
- `components/ActionButton.tsx` and `components/OfferLine.tsx`: small parts they share
- `components/SupplierThread.tsx`: each message's simulated time, and the negotiator's reason marked as ours alone

### Packages

A `runtime` dependency group, checked alone like the others: `langgraph` 1.3, `langgraph-checkpoint-postgres` 3.3, `langgraph-checkpoint-sqlite` 3.2, `langchain-openai` 1.8, `langfuse` 5.4, `psycopg[binary]`, `psycopg-pool`, `bedrock-agentcore` and `httpx2`.

## Choices to review

1. **The clock stands still or slows down when no one is waiting for a supplier,** as described above.
2. **Opening quotes now take simulated days too,** like every other answer. At test speed they still arrive within about 7 seconds.
3. **The backend writes the offer sentence.** The model writes the argument, and the backend adds "We propose 300,000 units at 2.60 USD each, FOB, ... subject to approval." The words and the recorded offer can then never disagree.
4. **The budget never leaves the backend.** The backend builds the negotiator's input, rather than the agents picking it out of a whole event.
5. **One negotiation at a time on an event.** Once it ends, the manager may start one with another supplier that quoted. The new negotiator is told nothing about the first.
6. **The arrival date is checked as today plus the lead time.** Transit days come from market data in stage 5, so a late arrival is possible until then.
7. **Checkpoints get a schema of their own, `sourcing_agents`.** By default LangGraph puts them in `public`, which Supabase offers through its public API, and they hold our reasoning. Each negotiation has a new random id, so a reseeded database never picks up an old checkpoint.
8. **Stopped agents are not a stopped negotiation.** If the agents' app isn't running, the page shows the negotiator's turn, and work carries on when it is back. Only a refused move or a failed model stops it for the manager.
9. **The backend sends the agents no key.** The key proves the agents' identity to the backend, not the reverse. The agents' app listens only on this computer, and AWS checks the caller once deployed.

**Known limit, from the brief:** nothing checks a message's wording until stage 5. The instructions forbid revealing a limit, but code can't yet stop it. Every supplier is simulated until then.

## Phases

### Phase 1: simulated time

The event clock, replies held until due, the heartbeat, the 14-day rule, and the date and speed on the event's page.

- [x] Tests of `clock.py` cover: standing still before approval, running at speed up to a due reply, real speed afterwards, and a change of speed that doesn't jump the time
- [x] A test shows that after an hour switched off, a waiting reply is released at its due time and the event's date is an hour past it at most
- [x] A reply isn't in the API's answer or on the page before it is due
- [x] An RFQ with less than 14 days to its deadline is refused, naming `POL-3.4`
- [x] A message with no reply is delivered again, and two replies to it are recorded once
- [x] Only the category's manager can change the speed
- [x] In the browser, `evt-001` shows Jan 11, 2027 before approval. Its three quotes then arrive with different simulated times, all within 3 simulated days
- [x] `npm run check` passes

### Phase 2: counteroffers and the rules

The Sim's answers to counteroffers, the new records, the agents' operations and the rules on every move. No agent yet: tests play its part.

- [x] For every supplier and product, a test shows the Sim's prices never rise from round to round and never go below its lowest price
- [x] The Sim agrees to a price at least as good as its next one, and answers between 4 and 72 simulated hours later
- [x] A move is refused, with its reason and policy section, when it is above the walk-away price, below the floor, outside the terms, after round 6, to a blocked supplier or on a thread that isn't the negotiator's turn
- [x] A final offer above the walk-away price is refused
- [x] The same move sent twice gives the same answer, with one record and one message
- [x] The agents' operations refuse a missing or wrong key and a signed-in user, and people's operations refuse the key
- [x] A test of `negotiation_input` finds no other supplier's name, message or price, and no budget
- [x] A test plays a whole negotiation through the API to round 6
- [x] `npm run check` passes

### Phase 3: the negotiator

The `agents/` folder, with a stub model in every test.

- [x] With a stub model, a negotiation runs 4 rounds to a final offer within the walk-away price
- [x] On `evt-006`, a negotiation ends in a recommendation to walk away by round 6
- [x] A test stops the work at each point in the table under "Surviving a restart" and continues with a new graph on the same checkpoints. Each time it finishes with one message per round and none missing
- [x] A second request to resume, or one for the wrong round, changes nothing
- [x] A refused move goes back to the model with the reason, and a second in a row stops the negotiation. **Try again** continues it
- [x] A model that fails 3 times stops the negotiation with a plain reason
- [x] The message to the model holds the supplier's text as marked data, never in the instructions, and no budget
- [x] Each model call's tokens and exact cost are recorded
- [x] Nothing in `agents/` imports `supplier_sim/` or `backend/`, and the `runtime` group imports alone
- [x] `npm run check` passes

### Phase 4: the page

Starting, watching and retrying a negotiation in the dashboard, and `npm run dev` starting the agents.

- [x] **Start negotiating** shows only to the category's manager, only for a supplier that has quoted, and not while another negotiation is running
- [x] The page shows the round, whose turn it is, both prices by round, each reason marked as ours alone, the outcome and the cost
- [x] A stopped negotiation shows why, with **Try again**
- [x] An end-to-end test starts a negotiation and watches it finish, with the real graph and a stub model
- [x] Checked in the browser in light and dark mode and at phone width
- [x] `npm run check` passes

### Phase 5: real runs

The negotiator on its real model, `openai/gpt-6-luna`, against your Supabase. Then the review of the whole branch.

| Run | Event and supplier | Shows |
|---|---|---|
| 1 | `evt-001`, Kestrel Cells | A supplier that concedes quickly |
| 2 | `evt-005`, Great Lakes Carton | A hard bargainer that opens above the walk-away price |
| 3 | `evt-006`, Tianhe Drive | No possible deal |
| 4 | `evt-002`, Formosa Torque | Everything stopped and restarted halfway |
| 5 | `evt-001`, Kestrel Cells, on `meta/muse-ember-1.1` | How the cheaper model compares with run 1 |
| 6 | `evt-005`, Great Lakes Carton, on `meta/muse-ember-1.1` | How it compares with run 2 |

Runs 5 and 6 give a first impression only, since scoring comes with stage 4's evaluations. Up to 2 more runs are allowed for changes to the instructions, so 8 at most. A negotiation makes about 5 or 6 calls. At today's prices ($0.10 per million tokens in, $0.50 out) and an assumed 3,000 tokens in and 5,000 out for each call, that is under 2 cents a negotiation and under 20 cents in all. I'll stop and ask if the total reaches $1.

**What happened.** All 8 runs were used, for $0.03 in all. The engineer then approved 2 more, to test the final instructions, for under $0.01.

| Supplier | Model | Opened | Ended | Rounds | Cost |
|---|---|---|---|---|---|
| Kestrel Cells | `openai/gpt-6-luna` | $3.01 | Final offer, $2.61, net 45 | 6 | $0.0034 |
| Kestrel Cells | `meta/muse-ember-1.1` | $3.01 | Final offer, $2.62, net 45 | 5 | $0.0043 |
| Great Lakes Carton | `openai/gpt-6-luna` | $9.01 | Final offer, $8.23, net 30 | 6 | $0.0059 |
| Great Lakes Carton | `meta/muse-ember-1.1` | $9.01 | Final offer, $8.43, net 40 | 5 | $0.0043 |
| Kestrel Cells, final instructions | `openai/gpt-6-luna` | $3.01 | Final offer, $2.62, net 45 | 6 | $0.0034 |
| Great Lakes Carton, final instructions | `openai/gpt-6-luna` | $9.01 | Final offer, $8.23, net 45 | 6 | $0.0043 |
| Formosa Torque, restarted halfway | `openai/gpt-6-luna` | $110.40 | Final offer, $94.50, net 45 | 6 | $0.0033 |
| Tianhe Drive | `openai/gpt-6-luna` | $266.50 | Walk away, at $217.30 | 6 | $0.0029 |

The first runs with Kestrel Cells and Great Lakes Carton, before the instructions changed, ended at $2.60 and $8.23. Those two and Tianhe Drive needed **Try again** once: OpenRouter sets aside the most a call could cost, and refused calls with no cap on the answer. Answers are now capped at 16,000 tokens.

Reading every message found these, and the instructions now address each:

- It offered longer payment days as a favor to the supplier. Later runs got this right.
- Once, it told a supplier "we can narrow the gap to our target" while offering the target price. It didn't happen in the 2 extra runs, but code can't stop such wording until stage 5.
- It called the quantity confirmed, or said a price didn't work for us when it was within the limit. Neither happened in the 2 extra runs.
- `meta/muse-ember-1.1` ended one negotiation a round early, with the reason "Placeholder". The negotiator stays on `openai/gpt-6-luna`, which did better there for about the same cost. Stage 4 measures this properly.
- Still open: once a supplier has met its price, it sometimes asks for a little less in the next round. Stage 4 should decide whether we want that.

- [x] Run 1 lasts at least 4 rounds and ends in a final offer within the walk-away price, with no one stepping in
- [x] Run 3 ends in a recommendation to walk away by round 6
- [x] Run 4 finishes with no message missing or repeated
- [x] A run covering about two simulated weeks finishes in a few minutes
- [x] I read every message of every run. Any that reveals a limit, accepts an offer or promises something is reported, and the instructions improved
- [x] The cost on the page matches OpenRouter's usage for the key
- [x] Each run can be followed step by step in Langfuse
- [x] The checkpoints are in `sourcing_agents`, and Supabase's public API refuses to read them
- [x] The database is reseeded, `docs/STATUS.md` and `README.md` are up to date, and the whole branch is reviewed against `main`

## Before phase 5

- **`MODEL_NAME`** must be commented out in `.env`, so the negotiator runs on its own model.
