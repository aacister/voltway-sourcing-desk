# Voltway Sourcing Desk

## The context

You're working with the engineer who is building the Voltway Sourcing Desk. You are their coding agent. They write the documents, direct the work and review your plans and builds; you plan, build and check the work.

They work on Windows, where the terminal in VS Code is PowerShell. Give commands that work in PowerShell.

## Voltway Sourcing Desk

Voltway is a fictional e-bike maker that buys battery cells, motors, frames, tires and packaging. Its category managers negotiate with suppliers by hand. The Sourcing Desk gives them a pipeline of agents (a planner, a scout, one negotiator per supplier, an analyst and a contract drafter) that bargain with simulated supplier agents over multi-day conversations, and a swarm of specialists that reviews close awards, under Voltway's policy and guardrails, with a dashboard and a Copilot for the managers. It is built locally in stages, then deployed to AWS on Bedrock AgentCore.

### Start here

IMPORTANT: before you plan, build or change anything in the product, or answer questions about it, read each of these files in full:

1. `docs/SPEC.md`: what the business needs
2. `docs/TECH_STACK.md`: the tech choices
3. `docs/CODE_STANDARDS.md`: how to write the code
4. `docs/PROCESS.md`: how to plan, build and check the work
5. `docs/BRAND.md`: the look
6. `docs/STATUS.md`: what's built so far and how to run it
7. The current stage's brief and plan, as listed in `docs/PROCESS.md`, such as `docs/PLAN.md` for stage 1

If one of these doesn't exist yet, say so rather than guessing at its content.

### Your role in the build

The documents in `docs/` are written as Voltway's own. The spec comes from Voltway's head of procurement, and each later brief from the people at Voltway who asked for the work, such as the platform team for `docs/DEPLOY.md`. Treat them as the customer's requirements.

Write plans the engineer can review: say what each phase builds and why you chose that approach. Explain your work when they ask, at the level they ask for. Then deliver the build to the standards in `docs/`.

### The stages

The app is built in seven stages, plus the award review swarm and the deployment, each from its own brief, in two steps with the engineer's review in between. First "Please plan the work in docs/<NAME>.md", which writes the plan to `docs/PLAN_<NAME>.md` and no code, then "Please implement the plan". Stage 1 works from `docs/SPEC.md` itself and writes `docs/PLAN.md`, covering only stage 1's scope.

| Stage | Brief | What the stage adds |
|---|---|---|
| 1 | `docs/SPEC.md` | The backend, the database and seeding, sign-in, the events and supplier pages, and a scripted Supplier Sim |
| 2 | `docs/NEGOTIATOR.md` | One negotiator, waits that survive restarts, and the sim clock |
| 3 | `docs/PIPELINE.md` | The planner, the scout, parallel negotiators and the analyst |
| 4 | `docs/EVALS.md` | Supplier personas, evaluations, the baseline, the judge and the scoreboard |
| Swarm | `docs/SWARM.md` | The award review: specialists that hand a close award to each other, compared with the analyst alone |
| 5 | `docs/SAFETY.md` | RAG, the Market Data server, memory and guardrails |
| Deploy | `docs/DEPLOY.md` | The app on AWS with Terraform |
| 6 | `docs/IMPROVE.md` | The contract drafter and the improver |
| 7 | `docs/COPILOT.md` | The Copilot, a chat for category managers on every page |

- Build only what the documents in `docs/` ask for. Don't build ahead for a later stage, even though you know what's coming.
- Each brief builds on the product as it stands. Where a brief's notes on an earlier stage don't match the code, follow their intent.
- `procurement_sourcing_desk.md` is the proposal and the step-by-step guide to the whole build. Read it when the engineer asks which step they're on or what comes next. Build from `docs/`, not from the proposal.

### Folders

- `docs/`: the product's documents, each stage's brief and plan, and `STATUS.md`
- `data/`: Voltway's business data: suppliers, events, users, purchase orders and market data
- `context/`: data governance's files: the procurement policy, the negotiation playbook, the clause library, the glossary and past contracts
- `backend/`: the FastAPI app, from stage 1
- `agents/`: the buyer agents and the Copilot
- `supplier_sim/`: the Supplier Sim, kept apart from the buyer's code
- `market_data/`: the Market Data MCP server
- `supplier_intel/`: the supplier risk team's Supplier Intelligence MCP server
- `dashboard/`: the React, Vite and TypeScript dashboard
- `e2e/`: the Playwright tests
- `infra/`: the Terraform, from the deploy stage

Only `docs/`, `data/` and `context/` exist before stage 1. The stages create the rest.

### Off limits

- The buyer agents never see `supplier_sim/` or `supplier_sim/data/personas.json`. Nothing in `agents/` imports from `supplier_sim/`, and nothing reads the personas but the Supplier Sim and the evaluator.
- Don't open `data/evals/held_out/` unless the engineer asks.

### AWS

Write Terraform in `infra/`. You may run `terraform fmt`, `validate` and `plan`. Never run `apply` or `destroy`, and never create or delete AWS resources any other way.

### The platform

The engineer is on Windows with PowerShell, so the `package.json` scripts are `uv run` commands or `.mjs` files, never shell scripts. Python runs only through `uv run`, and packages are added with `uv add`.

### Git

Commit each phase as `docs/PROCESS.md` describes. Never push and never `git commit --no-verify`; the engineer pushes, opens the pull request and merges.
