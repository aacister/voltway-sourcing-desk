# Voltway Sourcing Desk

**Work in progress.** Stage 2 of 7 is built: send an RFQ to simulated suppliers, then watch the first AI agent negotiate with one of them over several rounds. See [status](docs/STATUS.md).

A multi-agent AI application that negotiates with suppliers for Voltway, a fictional e-bike maker. It will be deployed to AWS, utilizing Amazon Bedrock AgentCore. People approve every RFQ and award via langgraph interrupts.

## Agents

- **Planner**: turns a request into an RFQ
- **Scout**: shortlists suppliers
- **Negotiators**: one per supplier, bargaining in parallel over several rounds
- **Analyst**: ranks the offers on total cost of ownership
- **Contract drafter**: assembles the contract
- **Improver**: proposes better agent configurations from evaluation results
- **Copilot**: a chat assistant for category managers

## AI components

- **Orchestration**: LangGraph and LangChain, with parallel subgraphs, human-in-the-loop approvals and durable checkpoints
- **Tools**: MCP servers for market data and supplier intelligence
- **RAG**: policy, playbook and contract clause search on pgvector
- **Guardrails**: checks for leaks, unapproved commitments and prompt injection
- **Evaluations**: simulated suppliers, a rule-based baseline and an LLM judge
- **Observability**: Langfuse tracing
- **AWS Bedrock AgentCore**: Runtime, Gateway, Memory and Identity, deployed with Terraform

The app itself uses FastAPI, React with TypeScript, and Supabase Postgres, with models through OpenRouter.

## Running it

With [uv](https://docs.astral.sh/uv/) and Node installed, and `.env` filled in from `.env.example`:

```powershell
uv sync
npm install
npm run seed
npm run dev
```

Open http://localhost:5173 and sign in as a user from `data/users.json`, with `USER_PASSWORD`.

## Process

Built in seven stages, plus the AWS deployment. Each stage is planned, reviewed, then built in small, tested phases. See the [spec](docs/SPEC.md), [tech stack](docs/TECH_STACK.md) and [process](docs/PROCESS.md).
