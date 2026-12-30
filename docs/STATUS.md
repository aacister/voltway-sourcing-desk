# Status

Stage 1 is in progress, from `docs/PLAN.md`.

| Phase | What it adds | Status |
|---|---|---|
| 1 | Project setup, checks, tables and seeding | Done |
| 2 | Sign-in and the read API | Done |
| 3 | The dashboard | Done |
| 4 | The Supplier Sim and the RFQ | Done |
| 5 | Sending an RFQ from the dashboard | Next |

## Running it

The dashboard shows events and suppliers. An RFQ can be approved and quoted through the API, but not from the dashboard yet.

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
