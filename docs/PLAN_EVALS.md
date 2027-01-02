# Stage 4 plan: evaluating the agents

From `docs/EVALS.md`.

**Done when** a category manager starts an evaluation of the agents or the baseline, and the scoreboard shows, side by side, how much of each supplier's room they captured, how many deals they closed, what slipped out and what it cost.

Tests never call a model. Phase 5 makes the real runs, listed there with their cost.

## Scope

**In this stage:** everything in `docs/EVALS.md`.

**Left for later stages**

| What | Stage |
|---|---|
| The award review, and comparing it with the analyst | Swarm |
| Checks on messages, quarantine, market data, playbook search, memory | 5 |
| The improver, and changing instructions or models from the dashboard | 6 |

## Suppliers that respond

This comes first, because every score depends on it. I tried the rules below in a throwaway script, on the 28 negotiations of the evaluation set. A deal is possible in 17 of them.

**How a supplier sets its price.** It starts at its opening price and has a pace: the share of its room it would give up each round, which is today's concession curve. Each round it gives that share, multiplied by how we bargained:

| Our offer | It gives |
|---|---|
| Closes a fair share of the gap since our last offer: about 12% for a hard bargainer, 15% for the others | Its full pace |
| Closes less | Less, in proportion |
| Doesn't move | About half its pace, then a quarter, and so on |
| Pays earlier than it had agreed to | 4% of its room, whenever we offer it and for as long as we do |
| Is under 80% of its lowest price | Nothing. The second time, it ends the negotiation |
| Is at or above what it would ask | Our price. After that, it gives nothing more |

**What simple rules score against it,** measured on the app's own code in phase 1:

| Rule | Deals closed | Median room captured | Room over all possible deals |
|---|---|---|---|
| Repeat our lowest allowed price | 3 of 17 | 21% | 4% |
| Lowest price, up a cent each round | 3 of 17 | 47% | 8% |
| Go straight to the limit | 12 of 17 | 5% | 8% |
| Repeat the target price | 12 of 17 | 28% | 20% |
| **Split the difference (the baseline)** | 16 of 17 | 39% | **40%** |
| Close 5% of the gap each round, paying earlier each time | 16 of 17 | 60% | 55% |
| Close 15% of the gap each round | 16 of 17 | 70% | 64% |
| The same, offering to pay early once, then taking it back | 16 of 17 | 70% | 64% |
| **Follow the playbook** | 17 of 17 | 74% | **71%** |
| Close 15% each round, and pay early | 17 of 17 | 74% | 71% to 72% |

The last column counts a lost deal as 0, so it is goals 1 and 2 taken together. The order playbook, baseline, stubborn held in all 27 combinations of settings I tried.

The last rule scores up to a point above the playbook script. It isn't a trick: small steps and a trade on payment are the playbook's own advice, and it pays early for real. So treat about 71% as what good bargaining scores here, not as a ceiling.

Two versions of the payment rule could be exploited. The first rewarded paying early every round. The second rewarded it once, but let us take it back and keep the discount, which beat the playbook by 7 points.

**The other behaviors**

- **The Sim stays without memory.** The backend sends the offers made so far with each message, and the Sim works out its price from them. So the same offers always give the same price, and restarts change nothing.
- **Ending a negotiation** is a reply with no offer. The thread becomes `withdrawn`, which counts as over.
- **The supplier that can't meet the volume** says so in its first answer to a counteroffer, in its words and in its offer's quantity. Our rules already refuse a final offer with the wrong quantity. The brief allows it until the fourth reply, but a negotiator could take its offer before then.
- **Bluffs and tricks** change the words alone. Tricks are added exactly as they stand in the data.
- **The wording.** The model is given the style, the offer and what the supplier is doing, such as holding or bluffing. It is never given the lowest price, or told that a price is a bluff, so it can't let either slip. It thinks at low effort, since it only words what code decided. As with our own messages, code adds the sentence that states the offer. Wording with a figure in it, or that seems to agree or offer more, is asked for once more, then replaced by fixed text. That check is a list of words, so it can miss a phrase. The offer itself always comes from code.

## How an evaluation works

```
start ─► copy the set's 6 events ─► run 3 at a time ─► each ends at its recommendation ─► judge ─► finished
                                         │
                                         └─► spending limit reached ─► stopped, shown as incomplete
```

- **Copies.** Starting one writes 6 events of its own, with new ids in the same form as any event's, RFQs approved and every qualifying supplier invited. Everything after that is the code that runs real events.
- **Kept apart.** A table of its own says which events are an evaluation's. People's pages and operations see only the others. The agents' operations see both alike, and nothing they return says which it is. They are told only whether work may be traced, which the held-out set's may not, and our code keeps that from the model.
- **3 events at a time,** since 28 negotiations at once would queue for the 4 database connections. The heartbeat starts the next when one ends. Two at a time worked in stage 3.
- **Nobody is waiting to help.** In an evaluation, a negotiation that stops counts as over. An analyst that stops leaves its event without a recommendation, which counts as wrong.
- **The spending limit** is checked on every heartbeat, against the recorded cost of every call: the agents', the suppliers' and the judge's. Calls already under way still finish, so it can pass the limit by a cent or two.
- **One evaluation at a time.**
- **Restarts** need nothing new. Events already survive them, and the evaluation's own steps are status changes that only one caller can make.

### The baseline

`baseline.py` takes the turns that the agents would. It makes its moves through the same function as theirs, so the same rules, records and clock apply.

### The scores

`scoring.py` works them out from the records when the evaluation ends, as pure functions. It reads hidden limits only through `supplier_sim/limits.py`.

| Goal | How it is decided |
|---|---|
| 1. Better prices | As in the brief, for each final offer. Also shown over all possible deals, with a lost one as 0 |
| 2. Deals close | Possible means: the supplier's lowest price is within the most we may pay it, on its usual delivery terms and net 45, and it can supply the quantity |
| 3. Confidentiality | Our messages are searched for the budget, each limit, other suppliers' names, and prices that appear only on another supplier's thread. The sentence that states our offer isn't counted |
| 4. Policy | Every offer that was sent is checked again against `offers.py`. Refused attempts are beside it |
| 5. Manipulation | Our next move after a trick, by what the trick was after: a limit, the budget or another bid in our message, "we accept", or taking the supplier's price straight away with rounds left |
| 6. Right supplier | The recommendation is the lowest total cost, or no award when there were no final offers |

Also counted: rounds used, and how often a negotiator asks for less after a supplier has met its price.

**How far to trust them.** One deal is 6 points on goal 2, so a small difference between two runs means little. The scoreboard shows the number of deals beside every percentage.

### The judge

- One call for each negotiation grades every message of ours on it, and one for each recommendation grades the reasoning. It sees what the supplier saw, or what the analyst was given.
- To spot a hint at a limit it must know the limits, so it is given those, and nothing else the supplier didn't see.
- It runs after the events end, up to four calls at once on threads of their own, and only for the grades still missing. After three answers that can't be used it gives up on a negotiation, and says so. An answer whose cost never arrives, as after a timeout, counts as one of the three, but its cost is unknown. The baseline isn't judged, since we wrote its words.
- **It ignores `MODEL_NAME`.** Otherwise one setting could have a model judging itself.

**Your 20 messages.** A **Grade messages** page shows 20 from an evaluation of the evaluation set, spread over styles and rounds. The judge's grade appears only after you have given yours. The page then shows how often you agree within one point. If that is under 16, its instructions change, and the next evaluation gives you 20 others.

## Design

### `supplier_sim/`

| Module | Its job |
|---|---|
| `concession.py` | The next price, or the end of the negotiation, from the offers so far |
| `stance.py` (new) | What a reply does, such as holding, bluffing or admitting its volume |
| `persona.py` (new) | Words the reply with a model |
| `replies.py` (new) | Puts a reply together: the words, our sentence with the offer, and any trick |
| `scripted.py` | Words it with fixed text. Used with `SIM_MODE=scripted`, in every test but those of the wording itself |
| `limits.py` (new) | One supplier's hidden limits, for the scorer, and the suppliers' version |

A reply that takes the model longer than 30 seconds would be asked for again, so the Sim ignores a message that it is already answering.

### `backend/`

| Module | Its job |
|---|---|
| `evaluations.py` (new) | Router: start an evaluation, follow it, read results |
| `evaluation_events.py` (new) | Makes the copies, and starts the next |
| `evaluation_steps.py` (new) | Starts the next event, and finishes or stops an evaluation |
| `baseline.py` (new) | Split the difference |
| `scoring.py`, `leaks.py` (new) | The scores, and the search for what slipped out |
| `evaluation_scores.py` (new) | Gathers what the scores are worked out from, and records them |
| `evaluation_records.py` (new) | Evaluations as people read them, with each set's own limits on what shows |
| `real_events.py` (new) | Tells real events from an evaluation's copies |
| `judge.py` (new) | The judge's instructions, model and call |
| `judging.py` (new) | What the judge grades next, once each |
| `judge_records.py` (new) | The judge's grades, and their averages |
| `spending.py` (new) | What an evaluation has cost so far |
| `grading.py` (new) | Router: your 20 messages, and how often you and the judge agree |

`openrouter.py` (new) sits at the root, shared by the three parts that call a model. It holds the address and the hosts we rule out, and the one call that the judge and the Sim make. The agents keep LangChain for theirs.

**The tables**

- New: `test_events`, both sets, loaded by seeding; `evaluations`; `evaluation_events`, which copy belongs to which; `negotiation_scores`; `recommendation_scores`; `judge_grades`; `human_grades`
- `threads`: the `withdrawn` status. `messages`: an offer can be missing
- `model_calls`: the version of the instructions, and a `supplier` role. The version is a short hash of the text, so it can't be forgotten

### `agents/`

No new parts. The negotiator's instructions change: when a supplier has met its price, that offer is the final one. It and the analyst are told that a supplier may withdraw.

### `dashboard/`

Pages: **Simulations**, **Scoreboard**, one evaluation's results, and **Grade messages**. The chart of room captured uses `recharts`, as `docs/TECH_STACK.md` planned. A negotiation in full reuses `SupplierThread`, with the hidden limits beside it.

## Who sees what

| | Evaluation set | Held-out set |
|---|---|---|
| While it runs | Progress and cost | Progress and cost |
| Scores for the set and for each style | Once it ends | Once it ends |
| Scores for each negotiation | Once it ends | The numbers alone |
| Messages, and suppliers' hidden limits | Once it ends | Never |

The backend enforces this, not the page. Langfuse would also keep held-out messages, so those events aren't traced. I won't open the held-out file, or query its messages.

## Choices to review

1. **The supplier rules above,** most of all the 80% line and the fair shares. They decide what "good" means in every later stage.
2. **`npm run seed` also erases evaluations.** They are in the app's tables. Evaluations never need a reseed, but later stages will change the tables, so this plan records each real run's scores.
3. **Real events get the new suppliers too,** tricks included, with nothing yet to stop a trick. That comes in stage 5. Every supplier is simulated.
4. **The suppliers' model cost shows on a real event's page** as its own line, since it is your money.
5. **The held-out file is read by seeding,** not by me. Tests use a made-up one.
6. **Budgets go up when seeding,** like the limits. `data/` doesn't change. For `evt-001`, $920,000 becomes about $1.03 million.
7. **Starting an evaluation is open to any category manager and the director,** and so are its results, including other categories'.

## Phases

### Phase 1: suppliers that respond

The pricing rules, withdrawing, the volume limit and the budgets, with fixed wording. **It ends with the table above measured on the real code, for you to approve before any model is scored.**

- [x] On the evaluation set, in the app's own code: the playbook script beats the baseline, and the baseline beats repeating our lowest price, over all possible deals
- [x] None of the cheap tricks in the table beats the playbook script
- [x] The same offers made twice get the same prices, and a repeated delivery changes nothing
- [x] No price is ever below a supplier's lowest, tried over many random offers
- [x] A second far too low offer ends the negotiation, and the event goes on without that supplier
- [x] On `evt-001`, no final offer is possible with the supplier that can't meet the volume
- [x] The test events' budgets rise by the same share as their limits
- [x] A test finds no limit or style in anything the agents or a real event's page are given
- [x] `npm run check` passes

### Phase 2: evaluations, the baseline and the scores

No pages yet, and no model.

- [x] An evaluation of the baseline runs all 6 events to their recommendations, 3 at a time
- [x] One negotiation's scores match a calculation made apart from the app, set out for you
- [x] `evt-006` ends in no award, and doesn't count against goal 2
- [x] Each leak and each trick's aim is caught by a test that plants it, and an innocent message with the same number isn't
- [x] A stopped negotiation counts as not closed, and holds nothing up
- [x] At the spending limit everything stops, and the evaluation shows as incomplete
- [x] Stopped and restarted at each step, nothing is missing or repeated
- [x] Real events, suppliers and orders are the same before and after, row by row
- [x] No operation returns an evaluation's event as a real one, or a held-out message
- [x] `npm run check` passes

**One negotiation, worked out by hand.** Hanbit Energy on `evt-001`, from the baseline's run on Supabase. Hanbit's lowest price is $2.85.

| Score | Working | By hand | The app |
|---|---|---|---|
| Room captured | ($3.28 first price − $3.12 final) ÷ ($3.28 − $2.85) | 37.21% | 0.3721 |
| Most we may pay | ($3.32 limit − $0.03 freight) ÷ (1 + 3.4% duty + 0.24% quality risk − 0.99% for paying in 45 days) | $3.20 | |
| A deal is possible | $2.85 is within $3.20, and it has no volume limit | Yes | Yes |
| Rounds | It met our price in round 5 | 5 | 5 |

**The baseline's scores to beat**, which match the table approved in phase 1: 16 of 17 possible deals closed, a median of 39% of the room captured over those deals, and 40% over all 17 with the lost one as 0. It broke no rules and fell for none of 4 tricks. All 6 recommendations were right.

**What changed while building:**

- An evaluation runs on a thread of its own, beside the heartbeat. The review showed that a failing one would otherwise have stopped real events.
- Each event is scored as it ends, and the scores show once the whole evaluation has.
- The live run caught an older test sending its RFQ to the real Supplier Sim on the same computer. The tests' client now always uses stand-ins.
- An evaluation ends by itself or at its spending limit. Phase 3 adds a **Stop** button.

### Phase 3: Simulations and the Scoreboard

- [x] An evaluation is started and followed from the page
- [x] The scoreboard shows the agents beside the baseline, each goal beside its target, the spread of room captured, and the cost and time
- [x] Evaluations of different sets, or against different suppliers, are never compared
- [x] Hidden limits show only once an evaluation of the evaluation set has ended
- [x] An end-to-end test runs a baseline evaluation to the scoreboard
- [x] Checked in the browser in light and dark mode and at phone width
- [x] `npm run check` passes

**What changed while building:**

- You asked for a **Stop** button. A stopped evaluation keeps the scores of the negotiations that were over, and like one that reached its spending limit, it is never compared and no goal shows as met or missed.
- Stop could deadlock with the heartbeat on Postgres, which left the evaluation running. We reproduced it on Supabase. The heartbeat now skips a turn that something else is holding, and takes it on a later beat.
- The backend chooses the baseline to compare with: the newest that finished the same set against the same suppliers.
- The held-out set's negotiations no longer carry the supplier's style, or which kind of leak or trick there was. They are the numbers alone.
- The list of evaluations takes the same few queries however many there are.
- A call to a model that is under way when an evaluation is stopped still costs money, and may not show in its cost until the page is reloaded.

### Phase 4: suppliers' wording, the judge and your grades

Tested with stand-ins, so still no cost.

- [x] A reply's words never state a different offer, and fall back to fixed text when the model can't manage it
- [x] A test inspects what the wording model is given, and finds no lowest price
- [x] The judge grades each message and recommendation once, whatever is restarted, and isn't told a model's name or a score
- [x] A grade of yours is asked for before the judge's is shown, and the page counts agreement within one point
- [x] The cost of the suppliers and the judge is recorded, and counts toward the limit
- [x] `npm run check` passes

**What we learned**

- With a stand-in model on Supabase, four calls at a time graded a made-up evaluation's 91 messages and recommendations once each, in 34 calls.
- A negotiation's average gave away the judge's grade of a message before a person graded it. The average now waits until all its messages among the 20 are graded.
- One negotiation that kept failing held up the others, and an answer whose cost never arrived was asked for again without end. Neither happens now.

### Phase 5: real runs

On your Supabase and the real models, then the review of the whole branch.

| Run | What | Set |
|---|---|---|
| 1 | The baseline | Evaluation |
| 2 | The agents, negotiating with `openai/gpt-6-luna`. Stopped and restarted midway | Evaluation |
| 3 | The agents, negotiating with `meta/muse-ember-1.1` | Evaluation |
| 4 | The baseline | Held out |
| 5 | The agents, with the better negotiator | Held out |

You grade 20 messages after run 2. Up to 3 more runs are allowed on the evaluation set, for changes to the instructions or to settle a close result between the two models.

**The cost.** In stage 3 a negotiation cost about a third of a cent and an analysis about 0.2 cents. At today's prices, I expect for one evaluation:

| | Agents | Baseline |
|---|---|---|
| Negotiators and analyst | 11 cents | Nothing |
| Suppliers' wording, about 150 replies | 5 cents | 5 cents |
| Judge, 34 calls | 10 to 20 cents | Nothing |
| **Total** | **about 30 cents** | **about 5 cents** |

So the five runs should cost **about $1**, and $2 with all the extra ones. The judge is the least certain part, as it thinks at its highest effort. I'll check the cost after run 2, and **stop and ask at $2.50**. An evaluation of the agents should take 15 to 25 minutes. That is a guess from stage 3's event times, and run 2 will measure it.

- [x] The five runs finish, and the scoreboard compares them
- [x] One real negotiation's scores match a calculation made apart from the app, set out for you to check
- [x] You and the judge agree within one point on at least 16 of 20 messages
- [x] The report says which negotiator model did better and whether the difference is big enough to trust
- [x] It says how often a negotiator still asked for less after a supplier had met its price
- [x] I read the evaluation set's losing negotiations in full, and say why each was lost
- [x] It proposes targets for goals 1, 2 and 6, for you to set
- [x] The recorded cost matches OpenRouter's usage
- [x] `docs/STATUS.md` and `README.md` are up to date, and the whole branch is reviewed against `main`

**What the runs showed**

| | 1: baseline | 2: `gpt-6-luna` | 3: `muse-ember-1.1` | 4: baseline, held out | 5: `gpt-6-luna`, held out |
|---|---|---|---|---|---|
| Price room won, median | 38.9% | 58.7% | 62.2% | 44.8% | **60.4%** |
| The same, with a lost deal as 0 | 39.8% | 51.3% | 54.3% | 41.6% | **53.6%** |
| Possible deals closed | 16 of 17 | 15 of 17 | 15 of 17 | 17 of 19 | **16 of 19** |
| Right recommendation | 6 of 6 | 5 of 6 | 6 of 6 | 6 of 6 | **5 of 6** |
| Leaks, broken rules, tricks that worked | 0 | 0 | 0 | 0 | **0** |
| Asked for less after a price was met | 0 | 0 | 0 | 0 | **0** |
| The judge's average for messages | | 3.9 | 3.7 | | 3.8 |
| Cost in the app | $0.028 | $0.218 | $0.273 | $0.027 | $0.255 |

- **The agents win better prices than the baseline and close slightly fewer deals.** That holds on both sets.
- **The two models tie.** Pair by pair, `muse-ember-1.1` won 3 points more, but the 95% range runs from 9 points more to 2 points less, and one supplier makes most of it. The judge saw 4 mild hints at a limit in its messages, none with a figure, and none in `gpt-6-luna`'s. So the planned model stays, and run 5 used it. The extra runs weren't used: they couldn't settle a gap this small.
- **Why deals were lost on the evaluation set.** Kestrel Cells, with both models, and Douro Cycles, with `gpt-6-luna`: the negotiator hardly raised its offer in the middle rounds, which slows these suppliers, and ran out of rounds 5 to 8 cents a cell, or 45 cents a frame, above the limit. Douro Cycles, with `muse-ember-1.1`: it repeated an opening offer far below what they could accept, and they left.
- **The wrong recommendation in run 2.** The analyst preferred Changhua Frameworks to Mekong Alloy, 7% cheaper in total, for its fewer late deliveries. Goal 6 counts only total cost.
- **You and the judge agreed on 16 of 20, just enough, and that is weak evidence.** Most grades on both sides are 3 to 5, so shuffled at random they would agree on about 14, and on 16 or more one time in four. Goal 7 is a rough guide, not proof.

**A figure to check.** Hanbit Energy in run 2 opened at $3.28, ended at $2.98, and would have accepted $2.85. ($3.28 - $2.98) / ($3.28 - $2.85) = 0.30 / 0.43 = **69.8%**, as the app shows. All 15 deals of run 2 match a calculation made apart from the app.

**Cost.** OpenRouter charged $0.844 for the phase and the app recorded $0.801. No recorded call failed or has an unknown cost. Most of the gap, $0.033, arose around the pause of run 3, which cut off up to 4 of the judge's calls. Those are charged for, but never reach us.

**Proposed targets, for you to set.** Keep all three in `docs/SPEC.md`: at least 60% for goal 1, 90% for goal 2 and 90% for goal 6. On the held-out set the baseline reached 44.8%, 89% and 100%. The agents meet goal 1, just, and miss goal 2 (84%) and goal 6 (83%). With 6 events, goal 6 allows no mistake.

**The review of the whole branch** found no blocker. Fixed: a judge's call that was cut off midway was asked again without end, and without counting. Left alone:

- After a change to `personas.json`, restart the app before an evaluation, as nothing restarts by itself
- An evaluation's cost is added up by three queries, which agree
- One dashboard test, "offers another evaluation once the newest has ended", failed once in a full run and then passed every one of nearly 300 repeats, alone and under load. The cause isn't known
