# Status

Stage 1 is built, from `docs/PLAN.md`, and stage 2, one negotiator, from `docs/PLAN_NEGOTIATOR.md`. Stage 3, the whole pipeline, is being built from `docs/PLAN_PIPELINE.md`.

| Stage 3 phase | What it adds | Status |
|---|---|---|
| 1 | Total cost, shipping time, and several negotiations at once | Done |
| 2 | From a request to an approved RFQ | Done |
| 3 | The shortlist, and negotiations side by side | Done |
| 4 | The comparison and the award | Next |
| 5 | Real runs | |

## Running it

A category manager signs in and types what they need on the Events page. The planner turns it into an RFQ, or asks for what is missing, and our systems suggest confidential prices from the last 6 months of orders. The 6 test events already have an RFQ.

The manager corrects the RFQ and prices, sees who qualifies, and approves it all at once. The product can't be changed, only asked for again in a new event. The scout then picks 3 to 5 suppliers, with its reasons, and the RFQ goes to them with no second approval. Each supplier's quote arrives on the event's page, after a few hours to three days of the event's own simulated time. At the usual speed that is a few seconds, and longer whenever a negotiator is thinking, because the event then runs in real time. The manager can switch to real time throughout. The simulated suppliers answer with fixed text.

A negotiator starts on each supplier as soon as it quotes, so approving an RFQ starts 3 to 5 negotiations at once. Each bargains by itself for up to 6 rounds, and ends with a final offer or a recommendation to walk away. The page shows them side by side, with what each has cost, and each opens in full. The manager can leave out a supplier whose negotiation hasn't ended, with a reason.

The planner, the scout and the negotiators call real models through OpenRouter. Without `MODEL_NAME` in `.env`, each uses its own.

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
