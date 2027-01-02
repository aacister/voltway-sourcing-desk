# Status

Stages 1 to 4 are built: the backend and dashboard from `docs/PLAN.md`, one negotiator from `docs/PLAN_NEGOTIATOR.md`, the whole pipeline from `docs/PLAN_PIPELINE.md`, and the evaluations from `docs/PLAN_EVALS.md`, which ends with the first real scores. The award review swarm is built from `docs/PLAN_SWARM.md`, which ends with what the comparison found.

| Swarm phase | What it adds | Status |
|---|---|---|
| 1 | A review's records, what each specialist may know, and the rules | Done |
| 2 | The three specialists and their handovers | Done |
| 3 | The review on the event's page | Done |
| 4 | The comparison of three ways of advising | Done |
| 5 | Real runs | Done |

**Review this award** has the specialists review a recommendation, which calls real models, at about half a cent. Nothing starts a review by itself. The event's page shows it turn by turn. The award goes ahead as before.

## Running it

A category manager signs in and types what they need on the Events page. The planner turns it into an RFQ, or asks for what is missing, and our systems suggest confidential prices from the last 6 months of orders. The 6 test events already have an RFQ.

The manager corrects the RFQ and prices, sees who qualifies, and approves it all at once. The product can't be changed, only asked for again in a new event. The scout then picks 3 to 5 suppliers, with its reasons, and the RFQ goes to them with no second approval. Each supplier's quote arrives on the event's page, after a few hours to three days of the event's own simulated time. At the usual speed that is a few seconds, and longer whenever a negotiator is thinking, because the event then runs in real time. The manager can switch to real time throughout. A model words the simulated suppliers' answers, while code prices each one by how we bargain and states the offer: a fair step forward gets more than holding still, and a second offer far below what they could accept ends the negotiation.

A negotiator starts on each supplier as soon as it quotes, so approving an RFQ starts 3 to 5 negotiations at once. Each bargains by itself for up to 6 rounds, and ends with a final offer, a recommendation to walk away, or the supplier ending it. The page shows them side by side, with what each has cost, and each opens in full. The manager can leave out a supplier whose negotiation hasn't ended, with a reason.

Once every negotiation is over, our systems rank the final offers by total cost, with every rate and its date, and the analyst recommends one, or no award. A person decides. The category manager can award up to their approval limit on price, and only the procurement director above it. Either can end an event at any point without an award, with a reason, and that stops everything on it. An awarded event is done: contracts come in stage 6.

**Simulations** runs an evaluation: the agents, or a simple rule with no model, negotiate over copies of the test events, and our systems score them. **Scoreboard** shows the scores beside the targets and the baseline's. Evaluating the agents calls real models, which costs money. The baseline costs only its suppliers' wording.

Simulations can also compare three ways of advising on 8 fixed awards: the analyst alone, the analyst asked 3 times, and the analyst with a review. Nobody negotiates, and a full run costs about $1.15. In the first one, a review did no better on close awards than asking the analyst 3 times, and took three times as long.

Once an evaluation of the agents finishes, a judge from another family of models grades each message and recommendation from 1 to 5. **Grade messages**, linked from the results, asks for your own grade of 20 messages before it shows the judge's, and counts how often you agree.

The planner, the scout, the negotiators and the analyst call real models through OpenRouter. Without `MODEL_NAME` in `.env`, each uses its own. The suppliers and the judge always use theirs. With `SIM_MODE=scripted`, suppliers answer with fixed text and no model.

```powershell
uv sync
npm install
npm run seed     # rebuilds the database from data/ and context/, and sets up the users' sign-ins
npm run dev      # the dashboard at http://localhost:5173, the backend at port 8000, the agents at 8080 and the Supplier Sim at 8082
npm run build    # builds the dashboard, which the backend then serves at port 8000
npm run e2e      # the end-to-end tests alone
npm run check    # every check
```

- `npm run seed` needs a `.env` file, copied from `.env.example`. With `DATABASE_URL` set it uses Supabase, and with it blank it uses SQLite in `sourcing.db`.
- The users are in `data/users.json`, and all sign in with `USER_PASSWORD`. Seeding resets their passwords to it.
- Seeding drops and rebuilds the app's tables, so anything done in the app is lost.
