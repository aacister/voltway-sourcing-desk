# Voltway Sourcing Desk

**Work in progress.** The documents are written; nothing is built yet. See [docs/STATUS.md](docs/STATUS.md) for progress.

A team of AI agents that runs sourcing events for Voltway, a fictional e-bike maker. The agents negotiate with simulated suppliers over several rounds, within Voltway's procurement policy. People approve every RFQ and award.

## How an event runs

1. The **planner** turns a request into an RFQ, which a category manager approves.
2. The **scout** shortlists 3 to 5 suppliers.
3. The **negotiators**, one per supplier, bargain in parallel for up to 6 rounds.
4. The **analyst** ranks the final offers on total cost of ownership, and a person approves the award.
5. The **contract drafter** assembles the contract.

Category managers follow it all on a dashboard, with a Copilot on every page.

## Tech stack

FastAPI, LangGraph, React with TypeScript, and Supabase Postgres, with models through OpenRouter. It will be deployed to AWS Bedrock AgentCore with Terraform.

## Process

The app is built in seven stages, plus a deployment to AWS between stages 5 and 6. Each stage has its own brief and is planned, reviewed, then built in small, tested phases.

1. Backend, database, sign-in and first pages
2. One negotiator
3. Full agent pipeline
4. Evaluations and scoreboard
5. Search over policy documents, memory and guardrails
6. Contract drafter and improver
7. Copilot

## Documents

- [Spec](docs/SPEC.md)
- [Tech stack](docs/TECH_STACK.md)
- [Code standards](docs/CODE_STANDARDS.md)
- [Process](docs/PROCESS.md)
- [Brand](docs/BRAND.md)
