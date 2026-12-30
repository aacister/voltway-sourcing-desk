# Status

Stage 1 is in progress, from `docs/PLAN.md`.

| Phase | What it adds | Status |
|---|---|---|
| 1 | Project setup, checks, tables and seeding | Done |
| 2 | Sign-in and the read API | Done |
| 3 | The dashboard | Next |
| 4 | The Supplier Sim and the RFQ | To do |
| 5 | Sending an RFQ from the dashboard | To do |

## Running it

The API runs, but there is no dashboard to open yet.

```powershell
uv sync
npm install
npm run seed     # rebuilds the database from data/ and sets up the users' sign-ins
npm run dev      # the backend at http://127.0.0.1:8000
npm run check    # every check
```

- `npm run seed` needs a `.env` file, copied from `.env.example`. With `DATABASE_URL` set it uses Supabase, and with it blank it uses SQLite in `sourcing.db`.
- The users are in `data/users.json`, and all sign in with `USER_PASSWORD`. Seeding resets their passwords to it.
- Seeding drops and rebuilds the app's tables, so anything done in the app is lost.
