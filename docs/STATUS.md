# Status

Stage 1 is built, from `docs/PLAN.md`. Stage 2, one negotiator from `docs/NEGOTIATOR.md`, is next.

| Phase | What it adds | Status |
|---|---|---|
| 1 | Project setup, checks, tables and seeding | Done |
| 2 | Sign-in and the read API | Done |
| 3 | The dashboard | Done |
| 4 | The Supplier Sim and the RFQ | Done |
| 5 | Sending an RFQ from the dashboard | Done |

## Running it

A category manager signs in, opens an event, picks 3 to 5 suppliers and approves its RFQ. Each supplier's quote then arrives on the event's page. No model is called yet, and the simulated suppliers answer with fixed text.

```powershell
uv sync
npm install
npm run seed     # rebuilds the database from data/ and sets up the users' sign-ins
npm run dev      # the dashboard at http://localhost:5173, the backend at port 8000 and the Supplier Sim at 8082
npm run build    # builds the dashboard, which the backend then serves at port 8000
npm run e2e      # the end-to-end tests alone
npm run check    # every check
```

- `npm run seed` needs a `.env` file, copied from `.env.example`. With `DATABASE_URL` set it uses Supabase, and with it blank it uses SQLite in `sourcing.db`.
- The users are in `data/users.json`, and all sign in with `USER_PASSWORD`. Seeding resets their passwords to it.
- Seeding drops and rebuilds the app's tables, so anything done in the app is lost.
