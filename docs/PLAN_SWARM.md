# Plan: the award review swarm

Builds `docs/SWARM.md`: three specialists that review a close award by handing it to each other, and a comparison that shows whether they are worth having.

## Scope

- A review of an award, started by our systems on a close call or by a person, while the event waits for its award
- The cost, supplier risk and policy specialists, who choose between them who goes next
- The rules on a review, enforced by the backend
- The review on the event's page as it happens, and afterwards
- A comparison of three ways of advising, on the same awards, on the scoreboard

The planner, the scout, the negotiators and the analyst don't change. Nor do the ranking and the rules on awards.

## How a review works

```
cost ⇄ supplier_risk ⇄ policy, each to either of the others, or to END
```

1. **It starts** when the analyst's recommendation is recorded, if the first two offers are within 2% or the recommended offer isn't first. Otherwise the category's manager or the director can ask for it, if there is a final offer.
2. **A specialist takes a turn.** It is given its own records and the review so far. It answers with what it found, the policy sections it cites, and one of two things: a handover, to one of the other two with a question, or a conclusion.
3. **The backend checks the turn,** records it and says what comes next. A refused turn goes back with the reason, up to 3 tries.
4. **The specialist's node sends the graph on** to the specialist it chose, with `Command(goto=...)`.

A review is in one of five states:

| State | When |
|---|---|
| Running | A specialist has a turn to take |
| Concluded | It has a shared view |
| No shared view | The 8 turns or the 5 cents ran out first. What was found is shown |
| Stopped | 3 tries at a turn failed. **Try again** takes the same turn afresh and keeps the finished ones |
| Not finished | The event was awarded or ended first |

### What each specialist is given

| | Cost | Supplier risk | Policy |
|---|---|---|---|
| The RFQ, who made final offers and at what price, the recommendation, the review so far | Yes | Yes | Yes |
| Each offer's total cost, with every part and rate | Yes | | |
| What would change the order of the first two offers | Yes | | |
| Each supplier's ratings, defect rate, risk score, late deliveries and rejected units | | Yes | |
| POL-1.3, POL-3 and POL-6, whether the award is sole-source, and which offers only the director may award | | | Yes |

- **The defect rate is in two columns,** because the brief puts it among both the cost rates and the risk records.
- **"What would change the order"** is worked out in code: the defect rate, duty rate or freight rate at which the second offer would cost less than the first. On stage 4's 0.6% call, that is a defect rate of 1.12% instead of 0.75%. Without it, a specialist could only guess at what would change its mind, and our systems refuse a figure that nobody was given.
- Each is also told how many turns are left and who hasn't spoken. The budget, the price limits and the negotiators' reasons are in none of it.

### The rules in code

- No conclusion until all three have had a turn, and no handover on turn 8. A turn 8 that fails 3 times ends the review with no shared view
- **Spending:** the agents ask the backend before every call, and no call starts once 4 cents are spent. An answer already paid for still counts. One call costs at most about 0.7 cents at today's prices, so a review stays under 5
- Every figure is one that the specialist was given, or that was said earlier in the review. Every policy section exists
- A preferred offer is a final offer of this event, or no award. Whether that agrees with the analyst is worked out in code
- A turn that arrives after the award is refused, and the review stays closed

## The comparison

**The awards.** 8 fixed ones in `data/evals/awards.json`, made from the evaluation set's events and the final offers in stage 4's real runs. None comes from the held-out set.

| Kind | Awards | From |
|---|---|---|
| Close, within 2% | 4 | Gaps of 0.1%, 0.6% and 1.7% as they happened, and one of about 1% with a price changed |
| Clear winner | 2 | Gaps of 6.6% and 8.0% as they happened |
| The cheapest is risky | 2 | Mekong Alloy, 7% cheaper, with 66% of orders late. Redwater Power, risk score 62, with its price lowered so that it comes first by 3% |

**The three ways,** each tried 8 times on each award, all on the analyst's model:

1. **The analyst alone:** its first answer
2. **The analyst asked 3 times:** the answer given most often, or the first if all three differ
3. **The analyst with a review** of that same first answer

Starting all three from the same first answer means that they differ only in what was added to it.

**How it runs.** It is an evaluation with a set of its own, `awards`, so the spending limit, **Stop**, the judge and restarts work as they do now. Each answer is a copy of the event, placed at the analyst's step with its final offers in. So the agents run exactly as they do on a real award. That makes 192 copies, of which 64 get a review, and 6 run at once.

**What is scored**

| Measure | How |
|---|---|
| Consistency | For each award, the share of the 8 tries that gave the most common advice |
| The right supplier | How often the advice is the lowest total cost. The two risky awards are reported on their own |
| Reasoning | The judge's grade on the first 3 tries of each. It gets the same form from all three and isn't told which way wrote it |
| Cost and time | For each award |

**What it can and can't show.** 8 tries at one award are not 8 awards. With 4 close calls, only a large difference will mean anything, and the report will show each award, not just the average.

**The decision rule, set before we see results.** Reviews keep starting by themselves only if, on the 4 close awards, they beat asking 3 times by at least 10 points on consistency or on the right supplier, and aren't worse on the other by more than 5. Otherwise a review runs only when someone asks. You make the final call.

## Design

### `backend/`

| Module | What it is for |
|---|---|
| `reviews.py` | What people may do: ask for a review, and have it try again |
| `review_steps.py` | Starting a review, by itself or when asked, trying again and closing it |
| `review_records.py` | A review as it is stored and shown |
| `review_input.py` | What each specialist may know, in one function for each |
| `review_rules.py` | Why a turn is refused |
| `agent_review_api.py` | The agents' operations: read the work, ask whether they may call a model, submit a turn, stop, record a call |
| `advice_awards.py` | The copies of the fixed awards, and which answers are reviewed and judged |
| `award_offers.py` | Puts an award's final offers on a copy, at the analyst's step |
| `advice_scores.py` | The three ways and their scores, worked out from the copies |

- `tco.py` gains `tipping_points`, pure functions like the rest of it.
- `agent_event_api.py` starts a review when one is due, for real events only. Ordinary evaluations don't change, so their scores still compare with stage 4's.
- `awards.py` and ending an event close a review that is running.
- `turns.py` asks the agents for reviews as it does for events and negotiations.
- **New tables:** `reviews`, `review_turns`, which keeps refused tries too, and `test_awards`. `model_calls` gains the review it belongs to, and `evaluation_events` the award and the number of the try.

### `agents/`

| Module | What it is for |
|---|---|
| `award_review.py` | The swarm: a node for each specialist |
| `specialists.py` | The three roles: their goals, and the shape of their answers |
| `review_work.py` | Carries on with a review from wherever it was left |

- `role_step.py` already asks, records the cost, submits and tries again, and survives a restart in between. It is tied to the event's operations today, so I'll first move those to `event_step.py`, then use what is left for the specialists too.
- `models.py` gains the three roles on `meta/muse-ember-1.1`, and `entrypoint.py` the operation `resume_review`.

I tested the handovers in a small graph with no model. Each specialist was a graph of its own that hands over from inside, and one was asked twice. Killed at 15 different points and restarted, it took the right route every time, with no turn missing or repeated. At worst, one model call was made again.

### `dashboard/`

- `AwardReview.tsx`: the button, the turns as they happen, the route, the conclusion and the cost, beside the recommendation
- `AdviceComparison.tsx`: the three ways side by side, reached from the scoreboard. Simulations can start one

## Choices to review

1. **The decision rule** above, and its 10 points.
2. **Close means within 2%** for starting a review, as the brief says. The analyst still calls a tie at 1%, as the policy does.
3. **Two of the 8 awards have a changed price.** Stage 4 had no award where a supplier with a high risk score came first.
4. **The right supplier is still the lowest total cost,** as in goal 6. On a 0.1% gap, a specialist may have good reasons for the second offer and will be counted wrong. The report will quote some of those reasons.
5. **The judge was only just trusted in stage 4.** So before the comparison I'll give it 4 sound recommendations and a spoiled version of each. If it doesn't grade all 4 spoiled ones lower, its grades are left out of the conclusion.
6. **A review shows its specialists' words as they are.** They name suppliers and prices, so only signed-in people see them, as with the recommendation.
7. **Your evaluations in Supabase will be erased** when phase 1 rebuilds the tables. Their scores are in `docs/PLAN_EVALS.md`.

## Phases

### Phase 1: a review's records and rules

The tables, what each specialist may know, the rules, and the operations for people and agents. No agent yet: tests play the specialists.

- [x] A recommendation with the first two offers within 2%, or for an offer that isn't first, starts one review. A clear one starts none, and nor does one in an evaluation
- [x] The category's manager and the director can ask for a review of an event that waits for its award with a final offer. Anyone else, a second review and an event with no offer are refused
- [x] A test inspects everything each specialist is given. It finds no budget, price limit or negotiator's reason, and nothing that belongs only to another
- [x] The tipping points match a calculation made apart from the app: at each one, the first two offers cost the same
- [x] Refused with the reason: a conclusion before all three have spoken, a handover on turn 8, an invented figure, a policy section that doesn't exist, and an offer that isn't a final one
- [x] A review ends at 8 turns, and no call starts after 4 cents
- [x] An award made during a review goes through and closes it, and a turn that arrives later changes nothing. The same holds for ending the event
- [x] The same turn submitted twice is recorded once
- [x] Nothing from a review is in a negotiator's input
- [x] The tables are rebuilt in Supabase, and `npm run check` passes

### Phase 2: the swarm

The three specialists and their graph, tested with a stand-in for the model.

- [x] With the stand-in choosing, two reviews take different routes, and one specialist is asked twice
- [x] No code in `agents/` chooses the next specialist. Only the specialist's answer does
- [x] A conclusion that comes too early is sent back, and the specialist hands over instead
- [x] A review that would go on for ever ends at 8 turns
- [x] Killed after any step of any turn and restarted, a review carries on with no turn missing or repeated, and no cost recorded twice
- [x] 3 failed tries stop it with the reason, and **Try again** carries on from that turn
- [x] The sourcing graph's tests pass unchanged after `role_step.py` is made general
- [x] On your Supabase with the stand-in, a review starts by itself on a close award, and survives everything being stopped

### Phase 3: the page

- [x] The page shows each turn as it happens: who spoke, what they found, who they chose and the question. The specialist at work pulses, and stays still for people who reduce motion
- [x] It shows the route, the conclusion, whether it agrees with the analyst, what would change its mind, what they disagree on, and the cost
- [x] **Review this award** and **Try again** show only to the people who may use them
- [x] The award form works during a review, and the review then shows as not finished
- [x] The whole review stays on the event after the award
- [x] An end-to-end test covers a review from the recommendation to the award
- [x] I check the page in the browser, in light and dark mode and at phone width

### Phase 4: the comparison

- [x] The 8 awards load, and their gaps and order match the table above
- [x] With the stand-in, a comparison makes 8 tries of each way on each award, and its scores match a calculation made apart from the app
- [x] The three ways of one try share the analyst's first answer
- [x] What the judge is given holds no sign of which way wrote it
- [x] A comparison stopped and restarted repeats no answer. **Stop** and the spending limit end it, and what was finished keeps its scores
- [x] It doesn't appear among the ordinary evaluations or as their baseline
- [x] The scoreboard shows the three ways by kind of award, and each award on its own

**Settled while building:**

- The two changed prices are Hai Phong Pack's, from $6.25 to $6.30, for a gap of 0.98%, and Redwater Power's, from $2.51 to $2.30, which puts it first by 2.83%. Whole cents don't come closer to 1% and 3%. I worked out all 8 gaps by hand too.
- **Only tries that gave all three ways an answer are scored,** so that all three cover the same tries. The page says how many were left out.
- A review that reaches no shared view counts as the analyst's advice, with the review's cost added. The page says how many did.
- **Cost and time:** asking 3 times costs all three answers and takes as long as the slowest, as they can be asked at once. A review adds its own to the first answer's. Our checks between steps, of a second or more, count against the review's time. The judge's cost isn't counted.
- **The judge** gets what the analyst and the policy specialist had between them, and is told not to mark down what a writer may not have had. Our systems now refuse a shared view that mentions the analyst, the specialists or the review. Each view still ends with what would change it, which the analyst isn't asked for, so the form isn't proof against a guess.
- The same advice from two ways of one try is graded once.
- With stand-in models on Supabase, one try of each award took 2 minutes 42 seconds, with everything killed once partway, and no answer, turn or grade was missing or repeated.

### Phase 5: real runs

On your Supabase and the real models, then the review of the whole branch.

| Run | What | Expected cost |
|---|---|---|
| 1 | Two real events with close awards, reviewed by themselves | 6 cents |
| 2 | The judge on 4 sound recommendations and 4 spoiled ones | 3 cents |
| 3 | A trial of the comparison, with one try of each award | 20 cents |
| 4 | The comparison in full | about $1.05 |

That is **about $1.35**. I may change the specialists' instructions after runs 1 and 3, but not after run 4, and would then repeat what was affected. One full comparison may be repeated if a fault spoils it. I'll **stop and ask at $2.50**. Your key has $3.85 left. The full comparison should take 30 to 40 minutes, a guess from the analyst's 20 seconds an answer.

- [x] On a close award, a review starts by itself and ends with a conclusion that cites its figures and policy sections
- [x] Two reviews of different awards take different routes, which the specialists chose
- [x] I read every review in run 1 and all 8 in run 3, and report any that misstates a figure, leaves out a disagreement or repeats itself
- [x] The report gives the three ways on each measure and each award, says what is too close to call, and applies the decision rule as written
- [x] One award's scores are set out for you to check by hand
- [x] The recorded cost matches OpenRouter's usage
- [x] `docs/STATUS.md` and `README.md` are up to date, and the whole branch is reviewed against `main`

#### What the comparison found

64 tries of each way, 8 for each award. Every review reached a shared view, and no try was left out.

| Awards | Way | Consistency | Lowest total cost | Judge | Cost | Time |
|---|---|---|---|---|---|---|
| Close (4) | Analyst alone | 96.9% | 31 of 32 | 4.8 | 0.25 cents | 32 s |
| | Asked 3 times | 100% | 32 of 32 | 4.8 | 0.72 cents | 36 s |
| | With a review | 100% | 32 of 32 | 4.8 | 0.85 cents | 104 s |
| Clear (2) | Analyst alone | 100% | 16 of 16 | 4.8 | 0.18 cents | 28 s |
| | Asked 3 times | 100% | 16 of 16 | 4.8 | 0.55 cents | 32 s |
| | With a review | 100% | 16 of 16 | 4.5 | 0.74 cents | 97 s |
| Cheapest is risky (2) | Analyst alone | 87.5% | 2 of 16 | 4.7 | 0.29 cents | 36 s |
| | Asked 3 times | 81.3% | 3 of 16 | 4.7 | 0.88 cents | 43 s |
| | With a review | 81.3% | 3 of 16 | 4.2 | 0.88 cents | 108 s |

How often each supplier was advised, where the ways differed. On the other 5 awards, all three advised the lowest total cost 8 times out of 8.

| Award | Alone | Asked 3 times | With a review |
|---|---|---|---|
| `close-tires-wide` | Siam Tread 7, Qingdao 1 | Siam Tread 8 | Siam Tread 8 |
| `risky-frames` | Changhua 6, Mekong 2 | Changhua 5, Mekong 3 | Changhua 6, Mekong 2 |
| `risky-cells` | Hanbit 8 | Hanbit 8 | Hanbit 7, Redwater 1 |

**The decision rule:** on the close awards, a review needed to beat asking 3 times by 10 points. It tied, at 100% on both measures. **So reviews don't earn their automatic start, and should run only when someone asks.** Nothing could have beaten 100%: the analyst alone was already right 31 times out of 32, so these awards left almost no room to improve. That says the analyst didn't need help on them, not that a review could never help.

**Too close to call:** everything between the ways except cost and time. One try is 12.5 points on one award. The judge's lower grades for reviews of the risky awards, 4.2 against 4.7, rest on 6 tries.

**What a review did change:** the advice, in 2 of 64. Once it corrected the analyst, which had paid 1.69% more for Qingdao Roadway's punctuality. Once it turned from Hanbit Energy to Redwater Power, risk score 62 with 78.3% of orders late, because no policy bars it. A person may well disagree with that one.

**Why the analyst passes over a cheaper supplier:** "Mekong Alloy had 66.1% late deliveries and a risk score of 38, compared with 43.8% late deliveries and a risk score of 18 for Changhua Frameworks, so I judge the reliability improvement worth the premium." The total cost doesn't count late deliveries. On the 0.1% gap, no way ever advised the second offer.

**The judge** graded all 4 spoiled recommendations lower: 5 to 1, 4 to 2, 4 to 2 and 5 to 1. So its grades count.

**The routes:** 5 different ones in 64 reviews. 53 went cost, supplier risk, policy, 7 went cost, policy, supplier risk, and 4 went back to somebody for a fourth turn. Only one recorded a disagreement.

#### One award to check by hand: `close-tires-wide`

Siam Tread has the lowest total cost. S is Siam Tread and Q is Qingdao Roadway. Costs are in dollars.

| Try | Answers 1, 2, 3 | Most common | After the review | Answer 1 | Answer 2 | Answer 3 | Review |
|---|---|---|---|---|---|---|---|
| 1 | S S S | S | S | 0.004281 | 0.002266 | 0.002685 | 0.004090 |
| 2 | S Q S | S | S | 0.002371 | 0.002172 | 0.004982 | 0.006446 |
| 3 | S S S | S | S | 0.003426 | 0.003264 | 0.001953 | 0.004505 |
| 4 | Q S S | S | S | 0.004403 | 0.003489 | 0.001889 | 0.007882 |
| 5 | S S S | S | S | 0.003316 | 0.001835 | 0.002771 | 0.004234 |
| 6 | S S S | S | S | 0.002436 | 0.001417 | 0.002689 | 0.006694 |
| 7 | S S S | S | S | 0.003319 | 0.001963 | 0.004807 | 0.006262 |
| 8 | S S S | S | S | 0.002979 | 0.003894 | 0.003886 | 0.005722 |
| **Sum** | | | | 0.026532 | 0.020301 | 0.025662 | 0.045835 |

- **Alone:** answer 1 is S in 7 of 8, so 87.5% consistent and 7 right. 0.026532 ÷ 8 = $0.003316
- **Asked 3 times:** S in 8 of 8, so 100%. (0.026532 + 0.020301 + 0.025662) ÷ 8 = $0.009062
- **With a review:** S in 8 of 8, so 100%. (0.026532 + 0.045835) ÷ 8 = $0.009046

#### What the runs led to

- **Run 1's two awards weren't close after all,** 3.35% and 14.24% apart, so I asked for their reviews. I showed the automatic start afterwards, with the real models on a local database: the 0.09% award started its own review, which concluded in 3 turns with its figures and policy sections.
- **Run 1's shared views ignored the main risk,** because the policy specialist spoke last and wrote only about policy. The instructions now say to weigh everything that was said and name the risk that remains.
- **The first trial stopped one review.** OpenRouter sent a reply that didn't say what it used, and our code crashed on it. Such a reply now counts as an unusable answer, for every agent. It didn't happen again.
- **In 3 of that trial's 8 reviews, the specialists asked each other about certifications** that none of them could see and our systems had already checked. They are now told so. I repeated the trial, and its 8 reviews were sound.
- **What I read:** both reviews in run 1, and all 16 in the two trials. No figure was wrong, which our code also checks, and no disagreement was left out. Some wording is loose, such as calling a lower price "partly offset" by duty. Findings repeat figures that an earlier turn gave.
- **The review of the branch** found no blockers. Asking 3 times left out what a failed answer cost, which is fixed with a test. No answer failed in run 4, so its scores didn't change.
- **Left as they are:** an outage on turn 8 ends a review for good, and an award made while a specialist is thinking is logged as an error, though it is handled correctly.

**Cost:** run 4 cost $1.15, and the app's record matches OpenRouter's within 0.2%. Phase 5 cost $1.66 in all, more than the $1.35 I expected, because of the second trial. Of that, about 2 cents is missing from our records, most likely the reply above and judge calls cut off when I paused the trials.
