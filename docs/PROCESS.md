# Process

How the Voltway Sourcing Desk is planned, built and checked. The app is built in seven stages, plus the award review swarm and the deployment, each from its own brief. No stage builds ahead of its brief.

## The commands

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook.

`npm run dev` starts each part that exists so far, passing `.env` to each, and reloads a part as its code changes:

| Part | Port |
|---|---|
| Backend | 8000 |
| Buyer agents (AgentCore app) | 8080 |
| Copilot (AgentCore app) | 8081 |
| Supplier Sim (AgentCore app) | 8082 |
| Market Data MCP server | 8006 |
| Supplier Intelligence MCP server | 8007 |
| Dashboard | 5173 |

`npm run seed` rebuilds the database `npm run dev` uses, on Supabase when `DATABASE_URL` is in `.env`: it loads `data/`, embeds `context/` into pgvector and creates the 4 users in Supabase Auth with `SUPABASE_SECRET_KEY` and `USER_PASSWORD`. `npm run build` builds the dashboard into `dashboard/dist`, which the backend serves beside `/api/`.

`npm run check` runs every check but the end-to-end tests at once with `concurrently`, each one's output shown in one piece, in this order, then the end-to-end tests on their own, since their timeouts need a machine that isn't busy:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage, across the machine's cores with pytest-xdist
- The group checks: each deployed part imports with only its dependency group installed (`server`, `runtime`, `sim` and `mcp`), in a temporary environment from uv's cache that leaves `.venv` alone
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests, also run alone with `npm run e2e`

The checks need no network and never read `.env`. The tests use SQLite, stub models, and stand-ins for AgentCore Runtime, the Gateway, Memory and Identity, Langfuse, the buyer agents, the Copilot, Supabase Auth and the judge, with the Supplier Sim in scripted mode. The end-to-end tests sign in through the Auth stand-in with a test password. Tables and connections on Supabase can be checked through the Supabase MCP server.

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## The stages

| Stage | What it builds | Brief | Plan |
|---|---|---|---|
| 1 | Backend, database and seeding, sign-in, the events and supplier pages, a scripted Supplier Sim | `docs/SPEC.md` | `docs/PLAN.md` |
| 2 | One negotiator, waits that survive restarts, the sim clock | `docs/NEGOTIATOR.md` | `docs/PLAN_NEGOTIATOR.md` |
| 3 | Planner, scout, parallel negotiators, analyst | `docs/PIPELINE.md` | `docs/PLAN_PIPELINE.md` |
| 4 | Supplier personas, evaluations, baseline, judge, scoreboard | `docs/EVALS.md` | `docs/PLAN_EVALS.md` |
| 5 | RAG, the Market Data server, memory, guardrails | `docs/SAFETY.md` | `docs/PLAN_SAFETY.md` |
| 6 | Contract drafter and improver | `docs/IMPROVE.md` | `docs/PLAN_IMPROVE.md` |
| 7 | The Copilot | `docs/COPILOT.md` | `docs/PLAN_COPILOT.md` |

The award review swarm comes between stages 4 and 5, from `docs/SWARM.md` and `docs/PLAN_SWARM.md`, because stage 4's evaluations show whether it is worth having. Deploying to AWS comes between stages 5 and 6, from `docs/DEPLOY.md` and `docs/PLAN_DEPLOY.md`. Each stage is built on its own branch, which the engineer merges.

## Planning

When asked to plan, as in "Please plan the work in `docs/NEGOTIATOR.md`", write the plan to `docs/PLAN_<NAME>.md` (`docs/PLAN.md` for stage 1) and write no code.

- Start with the design: the modules, what each one is for, and how they depend on each other. Check it against `docs/CODE_STANDARDS.md` before you write the phases. Describe each agent's instructions by their goals, never as a list of steps.
- Split the work into phases, usually 4 to 6, each building on the last.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Cover only the stage's brief. Nothing from a later stage creeps in.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, build one phase at a time. For each phase:

1. Build it, with tests. While you work, run only the tests for the code you're changing, without coverage, for example `uv run pytest backend/tests/test_webhook.py --no-cov`.
2. Check every success criterion and fix whatever fails. Then run `npm run check` and fix whatever fails.
3. Review the phase's changes, as described below, and fix what the review finds. After the fixes, run only the tests they touch, plus `npm run e2e` if they change the dashboard or the API.
4. Tick off its criteria in the plan and update `docs/STATUS.md`.
5. Commit without running `npm run check` again. The pre-commit hook reruns the checks; if it fails, fix the problem and commit again.
6. Report what the phase built, what the review found and what you changed, then stop and wait to be told to start the next phase.

When the last phase is done, review the whole branch against `main` in the same way. Fix what the review finds, run the tests the fixes touch, plus `npm run e2e` if they change the dashboard or the API, commit, and report.

## Reviewing

The checks show that the code works, but not that it is fit to merge. Every code change gets a review before it is committed.

- The reviewer is a fresh subagent that didn't write the code. Give it `docs/CODE_STANDARDS.md` and the diff, and ask it to review as a strict senior engineer deciding whether to merge the PR.
- It checks every standard, in particular: one way to call each service, with each URL written once; modules that keep to their own job and don't borrow each other's helpers; the framework's own way of doing things over hand-rolled code; functions that do one job; agent instructions written as goals; money never as a float; and the information barrier between `agents/` and `supplier_sim/`.
- Fix everything it would block the PR for before you commit. If you disagree with a finding, say so in your report instead of skipping it quietly.

## Rules

- Add tests with each change. Tests never call a model or AWS; use stub models and stand-ins.
- Every page needs a signed-in user. For browser checks with the Playwright MCP server, sign in with a user's email from `data/users.json` and `USER_PASSWORD` from `.env`: a category manager to act, and the procurement director for awards over $50,000, which a category manager can't approve.
- Before live runs with real models, reseed once with `npm run seed`. Keep to the runs the plan names, and report what they spent from the backend's records and the OpenRouter key's usage.
- Outside a plan, commit each change once you have checked and reviewed it, and run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Never run `terraform apply` or `terraform destroy`.
- Don't open `data/evals/held_out/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
