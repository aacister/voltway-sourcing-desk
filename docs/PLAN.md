# Stage 1 plan: backend, events and suppliers

From `docs/SPEC.md`, covering only stage 1's scope in `docs/PROCESS.md`.

**Done when** a category manager signs in, opens an event, approves its RFQ, and sees each invited supplier's quote arrive.

No model is called in this stage, so it costs nothing to run.

## Scope

**In this stage**

- The backend, with its database and seeding
- Sign-in with Supabase Auth
- The events list, event detail, supplier list and supplier profile pages
- Approving an RFQ and sending it to 3 to 5 suppliers
- A scripted Supplier Sim that answers each RFQ with its opening price, by signed webhook
- The checks, the pre-commit hook and the end-to-end tests that every later stage relies on

**Left for later stages**

| What | Stage |
|---|---|
| Counteroffers, the sim clock, the agents' API key | 2 |
| The planner, the scout, total cost, awards and the fairness check | 3 |
| Persona styles, tricks, volume limits, evaluations and the held-out events | 4 |
| Market data, the policy documents in search, and guardrails | 5 |
| Running on AWS | Deploy |

## How it works

```
Dashboard ── approve RFQ ──► Backend ── deliver_message ──► Supplier Sim
    ▲                          │  ▲                              │
    └──── polls the event ─────┘  └──── signed webhook ◄─────────┘
```

1. Seeding gives each event an RFQ, built in code from the event's details, and the status `waiting_for_rfq_approval`. The planner takes over writing RFQs in stage 3.
2. The event's category manager reviews the RFQ, picks 3 to 5 qualifying suppliers and approves it.
3. In one transaction, the backend moves the event to `negotiating`, opens a thread for each supplier and records the RFQ message on it.
4. After the transaction commits, it delivers each message to the Supplier Sim, which answers `{"accepted": true}` and works on its own thread.
5. The Sim posts each supplier's quote to the webhook. The backend checks the signature and records the quote.
6. The event page polls every 2 seconds while any supplier has yet to answer.

Delivery comes after the commit because a fast reply could otherwise arrive before its thread exists.

## Design

### `backend/`

| Module | Its job | Uses |
|---|---|---|
| `main.py` | The app: includes the routers and serves `dashboard/dist` | the routers |
| `database.py` | The engine, for Postgres or SQLite, from `DATABASE_URL` | |
| `tables.py` | The tables, in the `sourcing` schema, and the money column type | |
| `statuses.py` | The statuses an event can have, named once | |
| `dependencies.py` | What routers share: `Database`, `SignedIn` and `RequestedEvent` | `database`, `auth`, `users`, `event_records` |
| `supabase_project.py` | The one place with the Supabase project's address | |
| `auth.py` | Checks an access token and returns its email address | `supabase_project` |
| `users.py` | Finds a user by email address | `tables` |
| `me.py` | Router: the signed-in user | `users` |
| `clock.py` | The time. Real time for now; the sim clock joins in stage 2 | |
| `event_records.py` | Events with their RFQs and threads, read from the database | `tables`, `thread_records` |
| `thread_records.py` | Threads, messages and offers, read from the database | `tables` |
| `supplier_records.py` | Suppliers, read from the database | `tables` |
| `events.py` | Router: list events, get one event in full | `event_records` |
| `rfqs.py` | Router: list an event's candidate suppliers, approve an RFQ | `eligibility`, `supplier_records`, `rfq_message`, `threads` |
| `rfq_message.py` | The RFQ as a supplier sees it. The one place that decides what leaves Voltway | |
| `eligibility.py` | Pure rules on who may be invited, each naming its policy section | |
| `threads.py` | Router: open threads, deliver messages, send one again, receive a reply | `webhook`, `suppliers`, `supplier_service`, `rfq_message`, `thread_records` |
| `webhook.py` | Checks the Sim's signature | `clock` |
| `suppliers.py` | Router: list suppliers, get a profile. Also refuses a blocked supplier | `spend`, `supplier_records`, `eligibility`, `tables` |
| `spend.py` | Pure functions: spend by year, late deliveries, rejected units | |
| `supplier_service.py` | `deliver_message`, the one way to the Sim | `runtime_calls` |
| `runtime_calls.py` | Sends an operation to an AgentCore app's `/invocations` | |
| `seed.py` | Rebuilds the tables from `data/` | `tables`, `auth_users` |
| `auth_users.py` | Creates the 4 users in Supabase Auth | `supabase_project` |

Endpoints are plain `def` functions, since every database call is synchronous.

### Tables

| Table | Holds |
|---|---|
| `users` | Name, email, role, categories and approval limit |
| `suppliers` | Everything in `suppliers.json` |
| `purchase_orders` | Everything in `spend.json` |
| `events` | The request, dates, status, budget, target, walk-away and floor |
| `rfqs` | One for each event: what suppliers are told, who approved it and when |
| `threads` | One for each invited supplier: its status, and the reason for inviting a high-risk one |
| `messages` | Sender, text, time, whether it was delivered, and the offer's price, currency, quantity and terms |

- **Fairness is built in.** The RFQ and its deadline are stored once for each event, so two suppliers can't be given different ones.
- **Money is `numeric` in Postgres and text in SQLite.** SQLite has no decimal type, and would otherwise turn money into floats.
- **No migrations.** `npm run seed` drops and rebuilds the app's own tables.

### API

| Operation | Request | Who |
|---|---|---|
| `get_me` | `GET /api/me` | Anyone signed in |
| `list_events` | `GET /api/events` | Anyone signed in |
| `get_event` | `GET /api/events/{event_id}` | Anyone signed in |
| `list_candidates` | `GET /api/events/{event_id}/candidates` | Anyone signed in |
| `approve_rfq` | `POST /api/events/{event_id}/approve-rfq` | The category manager for the event's category |
| `resend_message` | `POST /api/messages/{message_id}/resend` | The category manager for the event's category |
| `list_suppliers` | `GET /api/suppliers` | Anyone signed in |
| `get_supplier` | `GET /api/suppliers/{supplier_id}` | Anyone signed in |
| `receive_reply` | `POST /api/webhooks/supplier` | The Supplier Sim, by signature |

**Answers when something is refused**

| Code | When |
|---|---|
| 401 | No valid sign-in, or a webhook with a bad or old signature |
| 403 | Signed in, but not the category manager for this event |
| 404 | No such event, supplier or message |
| 409 | The RFQ is already approved, the reply is already recorded, or the supplier to send to again has already answered |
| 422 | A policy rule, with its section: not 3 to 5 suppliers (`POL-3.1`), lacking a certification (`POL-2.3`), not qualified in another way or no reason for a high-risk supplier (`POL-3.2`), blocked (`POL-3.3`) |
| 502 | The Supplier Sim can't be reached when a message is sent again |

Approving and recording a reply are each a conditional update that checks its row count, so doing either twice changes nothing.

### Signing the webhook

- The header is `X-Sourcing-Signature: t=<unix time>,v1=<hex>`.
- The signature is an HMAC-SHA256 of `<unix time>.<body>` with `SUPPLIER_WEBHOOK_SECRET`.
- The backend compares it with `hmac.compare_digest`, and refuses one more than 5 minutes old.

### `supplier_sim/`

| Module | Its job |
|---|---|
| `entrypoint.py` | The `BedrockAgentCoreApp`: reads `deliver_message`, accepts it, and works on a thread registered with `add_async_task` |
| `conversation.py` | The message it takes and the reply it gives, as models |
| `personas.py` | The one reader of `personas.json` |
| `profiles.py` | Each supplier's normal terms, from `data/suppliers.json` |
| `concession.py` | The opening price: the reservation price plus the opening markup |
| `scripted.py` | The fixed reply text and its offer |
| `webhook.py` | Signs the reply and posts it to the backend |

It shares no code with `backend/`. Each side writes its own half of the signature, as `docs/CODE_STANDARDS.md` requires.

### `dashboard/`

| Part | Its job |
|---|---|
| `auth.ts` | Sign in, sign out and the current token, on `supabase-js` |
| `connection.ts` | Sends a request with the token, and signs out on a 401 |
| `api.ts` | One typed function for each operation |
| `format.ts` | Money, dates and statuses as text. Money stays a string and is never calculated |
| `useLoad.ts` | Loads data for a page, and polls while the data says it is still changing |
| `useAction.ts` | Runs a button's action, with its busy state and what went wrong |
| `problem.ts` | What went wrong, in words |
| `pages/` | `SignIn`, `Events`, `EventDetail`, `Suppliers`, `SupplierProfile` |
| `components/` | The header, status icon, tables, lists of facts, the RFQ card, the supplier picker and the supplier thread |
| `theme.css` | The colors, fonts and surfaces in `docs/BRAND.md`, light and dark by the system's setting |

### `e2e/`

Playwright tests against the built dashboard, served by the real backend on SQLite with the real scripted Sim, on ports of their own. The only stand-in is Supabase Auth: a small local server that signs tokens with its own key and publishes the public half, so the real sign-in code is tested.

## Libraries

Checked on 2026-12-30. These are the latest versions, except TypeScript.

| Part | Packages |
|---|---|
| Backend | FastAPI 0.170, SQLAlchemy 2.1, psycopg 3.3, PyJWT 2.15, httpx2 2.18, uvicorn 0.58. In development `watchfiles` reloads it, because on Windows uvicorn's own reloader sends a Ctrl+C that also stops the dashboard |
| Supplier Sim | bedrock-agentcore 1.30, httpx2 2.18 |
| Python checks | ruff 0.17, pyright 1.1, pytest 9.2, pytest-cov 7.1, pytest-xdist 3.9 |
| Dashboard | React 19.3, React Router 8.5, Vite 8.4, lucide-react 1.97, supabase-js 2.121 |
| Fonts | The brand's Google Fonts from Fontsource packages, so the app and its tests make no request to Google |
| Dashboard checks | Testing Library 16.3, jsdom 31, TypeScript 6.0, ESLint 10, typescript-eslint 8.79, Prettier 3.10, vitest 5.1, Playwright 1.66 |

TypeScript stays at 6.0 because typescript-eslint doesn't support 7 yet. `@supabase/ssr`, now in `package.json`, is removed: it is for server-rendered apps.

## Choices to review

1. **The RFQ asks for quotes in US dollars.** `POL-2.1` has the RFQ name a currency. Choosing dollars means offers need no conversion. The alternative is each supplier's own currency, which needs market data that arrives in stage 5.
2. **The agents' key is never sent to the Supplier Sim.** `docs/TECH_STACK.md` had all local calls carry it, but the Sim plays outside suppliers and shouldn't hold a key to our systems. I've updated that line.
3. **Only the 6 evaluation events are loaded.** The held-out ones stay unopened until stage 4 needs them.
4. **Replies arrive within seconds.** The sim clock in stage 2 adds realistic waits. Until then, times on the page are real, while event dates are in 2027.
5. **Every supplier quotes the full quantity.** Real volume limits come with the personas in stage 4.
6. **Lead time isn't checked when choosing suppliers.** It needs transit times from the market data. The candidate list shows each supplier's lead time for the manager to judge.
7. **The procurement director can see every event but not approve an RFQ**, following `POL-2.2`.
8. **The 14 days between sending an RFQ and its deadline aren't checked** (`POL-3.4`). Until the sim clock arrives in stage 2, an RFQ is sent on today's real date, which means nothing beside a 2027 deadline. Stage 2's plan should add the check.

## Phases

Each phase ends as `docs/PROCESS.md` says: check the criteria, run `npm run check`, get a review, update `docs/STATUS.md`, commit, report and stop.

### Phase 1: Foundation, tables and seeding

The project setup, every check, the tables, and loading `data/`. The checks come first so that all later code is held to them.

- `pyproject.toml` on Python 3.12, with the `server` group and a development group. The `sim` group comes with the Sim in phase 4
- `package.json` scripts: `seed` and `check`. The others come with the parts they run: `dev` in phase 2, and `build` and `e2e` in phase 3
- `dashboard/src/format.ts`, so the TypeScript checks have real code to check
- `.gitattributes` with LF line endings, so the hook runs on Windows, and the hook itself, turned on by `npm install`
- `database.py`, `tables.py`, `clock.py`, `spend.py` and the data half of `seed.py`

**Success criteria**

- [x] From a clean clone, `uv sync` and `npm install` succeed, and `git config core.hooksPath` shows the hook folder
- [x] `npm run check` passes with no network and with `.env` renamed away
- [x] A commit with a lint error is refused by the hook
- [x] Seeding SQLite gives 4 users, 25 suppliers, 1,500 purchase orders, 6 events and 6 RFQs
- [x] A test stores `0.10` and `885000.00` and reads back equal `Decimal`s on SQLite
- [x] `npm run seed` on Supabase gives the same counts, confirmed through the Supabase MCP server, with every app table in `sourcing`
- [x] Running `npm run seed` twice gives the same counts
- [x] A request to Supabase's Data API with the publishable key can't read the `sourcing` tables

### Phase 2: Sign-in and the read API

`auth.py`, `dependencies.py`, `auth_users.py`, `events.py`, `suppliers.py` and `eligibility.py`.

- Creating a user is proved against Supabase first, since it might refuse the seed users' `.example` addresses. If it does, I'll stop and ask before changing them.

**Success criteria**

- [x] `npm run seed` creates the 4 users in Supabase Auth, and running it again succeeds
- [x] Maya signs in to Supabase with `USER_PASSWORD`, and `GET /api/me` with her token returns her name and role
- [x] Tests refuse a missing, expired, wrongly signed, wrong-audience and wrong-issuer token, and a valid token for an unknown email, each with a 401
- [x] A test goes through every route in the app and finds that each one but the webhook refuses a request with no sign-in
- [x] `GET /api/events` returns 6 events with their statuses, and money as strings
- [x] `GET /api/events/evt-001/candidates` returns 5 suppliers, all qualified. For `evt-003` it returns 5, with Pearl Delta Frames not qualified and `POL-3.3` as a reason
- [x] `GET /api/suppliers/redwater-power` shows 78% of orders late, matching `data/SEED_NOTES.md`

### Phase 3: The dashboard

Sign-in and the four pages, reading only, with the end-to-end tests set up.

**Success criteria**

- [x] `npm run dev` starts the backend and the dashboard, and both reload when their code changes
- [x] In the browser: with no sign-in, every page leads to the sign-in page. A wrong password shows a clear message
- [x] In the browser: Maya sees 6 events, opens `evt-001`, and sees its RFQ, with budget, target and walk-away marked confidential
- [x] In the browser: the supplier list marks Pearl Delta Frames as blocked, and Kestrel Cells' profile shows its terms, ratings, risk and three years of spend
- [x] Each page is checked in light and dark mode against `docs/BRAND.md`
- [x] `npm run build` succeeds, and the backend serves the dashboard at port 8000, including a page opened directly by its address
- [x] `npm run e2e` covers sign-in, sign-out and all four pages

### Phase 4: The Supplier Sim and the RFQ

`rfqs.py`, `rfq_message.py`, `threads.py`, `webhook.py`, `supplier_service.py`, `runtime_calls.py` and all of `supplier_sim/`.

**Success criteria**

- [x] With `npm run dev`, approving `evt-001` for Kestrel, Hanbit and Mizuho by API records three quotes within 5 seconds
- [x] Each quote equals the supplier's reservation price plus its markup: 3.01, 3.28 and 3.42 US dollars, to the cent
- [x] A test checks that what the Sim receives holds no budget, target, walk-away or floor, and no other supplier's name
- [x] Tests refuse 2 suppliers, 6 suppliers, a repeated supplier, a blocked one, one from another category, one below its minimum order, and Redwater Power with no reason, each with a 422 naming its policy section
- [x] Tests refuse approval by the director and by another category's manager with a 403, and a second approval with a 409
- [x] Tests refuse a webhook with a missing, wrong or old signature or a changed body with a 401, and a repeated reply with a 409 and no second message
- [x] With the Sim stopped, approving still succeeds, the messages show as not delivered, and sending one again after starting the Sim works
- [x] A test checks that nothing in `backend/` or `dashboard/` reads `personas.json` or imports `supplier_sim`
- [x] The group checks pass for `server` and `sim`

### Phase 5: Sending an RFQ from the dashboard

The supplier picker, the approval and the supplier threads.

- **Send again** is offered on any thread still waiting for its supplier, not only when the message wasn't delivered: a quote can also be lost on its way back.

**Success criteria**

- [x] In the browser: Maya opens `evt-001`, picks 3 suppliers, approves, and sees the quotes arrive without reloading
- [x] In the browser: suppliers that don't qualify can't be picked and show why. Picking Redwater Power asks for a reason
- [x] In the browser: **Approve and send** works only with 3 to 5 suppliers picked, and isn't shown to Helen or to another category's manager
- [x] In the browser: a message that wasn't delivered is marked, with a button to send it again
- [x] An end-to-end test covers the whole path, from sign-in to three quotes
- [x] The page stops polling once every supplier has answered
- [x] `README.md` and `docs/STATUS.md` say what is built and how to run it
- [x] The whole branch has been reviewed against `main`, and the findings are fixed

## Needed from you

1. **A branch for the stage**, as `docs/PROCESS.md` asks: `git switch main`, `git pull`, then `git switch -c feature/stage1-backend`.
2. **Before phase 1:** the go-ahead for `npm run seed` to create the `sourcing` schema and tables in your Supabase project. The project has no app tables now.
3. **Before phase 3:** approval of the Playwright MCP server, which phase 1 adds to `.mcp.json` for the browser checks. Claude Code asks when it restarts.
