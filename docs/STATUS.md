# Status

Stage 1 is in progress, from `docs/PLAN.md`.

| Phase | What it adds | Status |
|---|---|---|
| 1 | Project setup, checks, tables and seeding | Done |
| 2 | Sign-in and the read API | Next |
| 3 | The dashboard | To do |
| 4 | The Supplier Sim and the RFQ | To do |
| 5 | Sending an RFQ from the dashboard | To do |

## Running it

There is no app to open yet.

```powershell
uv sync
npm install
npm run seed     # rebuilds the database from data/
npm run check    # every check
```

- `npm run seed` needs a `.env` file, copied from `.env.example`. With `DATABASE_URL` set it uses Supabase, and with it blank it uses SQLite in `sourcing.db`.
- Seeding drops and rebuilds the app's tables, so anything done in the app is lost.
