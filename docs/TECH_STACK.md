# Tech stack

The module names, ports and settings below are the intended design for Voltway's Sourcing Desk, matching `docs/CODE_STANDARDS.md`. A plan may change them, and when it does, it updates both documents in the same change.

## The parts

### `backend/`

FastAPI with SQLAlchemy Core, so each query is written once for both databases.

- **The database.** With `DATABASE_URL` set, the backend uses Supabase Postgres through the session pooler, with every table in the `sourcing` schema and at most 4 connections. Otherwise it uses SQLite, as in the tests.
- **The modules.** `main.py` holds the app. `events.py`, `suppliers.py`, `rfqs.py`, `threads.py`, `awards.py`, `evaluations.py`, `configuration.py` and `copilot.py` are `APIRouter`s, which share the `Database`, `SignedIn` and `AgentKey` dependencies in `dependencies.py`. Every operation has an `operation_id`, a one-line docstring and no optional inputs.
- **The records:**
  - events, RFQs and invitations
  - supplier threads and their messages, each with its structured offer
  - offers, guardrail flags and quarantined messages
  - recommendations, awards and contracts
  - evaluation runs and their results
  - the agents' configuration versions, as versioned records with diffs from `difflib`

  Each message records the policy and playbook sections it cites.
- **The rules, enforced whatever the agents do:**
  - `offers.py` refuses an offer above the negotiator's walk-away price or below the RFQ's floor. That price is the highest that keeps the offer's total cost within the event's walk-away limit.
  - `awards.py` makes an award only for a signed-in user within their limit: the procurement director over $50,000, otherwise the category manager. A sole-source award needs a recorded justification.
  - `fairness.py` checks that every invited supplier has the same RFQ and deadline.
  - `suppliers.py` refuses any message to a supplier on the blocked list.

  Each refusal is a 422 naming the policy section, or a 403 for an award over the person's limit.
- **Total cost of ownership** is `tco.py`: pure functions of the offer and the market data (price, freight, duties, payment terms and quality risk), with `Decimal` throughout.
- **The sim clock** is `clock.py`. Each event has its own simulated time and speed, and every part reads the time only through it. The speed applies only while every message of ours has an answer on its way or in, at least one is on its way, and no negotiator has a turn to take. Otherwise the clock runs at real speed. A supplier's reply carries the simulated time it's due, and the clock releases it then.
- **The Supplier Sim's webhook** is `POST /api/webhooks/supplier`, checked in `webhook.py`: an HMAC-SHA256 of the body and a timestamp with `SUPPLIER_WEBHOOK_SECRET`, in the `X-Sourcing-Signature` header, compared with `hmac.compare_digest`. A reply that fails the check is refused with a 401. A valid reply is recorded, then the backend asks the buyer agents to resume that supplier's thread.
- **Reaching the other parts.** The backend reaches the buyer agents through `agent_service.py`, the Copilot through `copilot_service.py` and the Supplier Sim through `supplier_service.py`, one JSON payload per operation. All three send on `runtime_calls.py`, which uses one of two routes:
  - on the laptop: the AgentCore app's `/invocations` at its local port, which only this computer can reach. None of them is sent the agents' key, which proves the agents' identity to the backend
  - on AWS: boto3's `invoke_agent_runtime`, when `SOURCING_AGENT_RUNTIME`, `SOURCING_COPILOT_RUNTIME` or `SOURCING_SIM_RUNTIME` names a runtime
- **The Gateway's view of the app.** `agent_api.py` serves the OpenAPI document of the operations the agents may call (`get_negotiation`, `make_move`, `record_stop` and `record_model_call`, with more from later stages) at `GET /api/agent/openapi.json`, for the Gateway's Sourcing App target. The document itself comes with the deploy stage. `award_contract` is not in it.
- **Who may call what:**
  - A request with the agents' key is the agents': `api_key.py` compares the `X-API-Key` header with `SOURCING_API_KEY` using `secrets.compare_digest`.
  - Every other route needs a signed-in user. `auth.py` checks each Supabase access token with PyJWT's `PyJWKClient` against the project's public keys, and finds the user by the token's email.
  - The key never stands in for a user.
- **Scoring and judging.** `scoring.py` computes the evaluation criteria, reading suppliers' hidden limits only through `supplier_sim/limits.py`. `judge.py` asks the judge model through the root's `openrouter.py`, and ignores `MODEL_NAME`. An evaluation runs copies of the test events, which people's operations never return as real ones. `baseline.py` takes the baseline's turns through the same function as the agents' moves. The comparison of ways to advise on an award is an evaluation too, on the fixed awards in `data/evals/awards.json`.

### `agents/`

The buyer agents, in parts kept apart as `docs/CODE_STANDARDS.md` describes.

- **The sourcing graph** (`graph.py`) is a hand-written LangGraph `StateGraph`:

  ```
  plan → wait_for_approval (interrupt) → shortlist → wait_for_negotiations (interrupt) → analyze
  ```

  `plan`, `shortlist` and `analyze` are one subgraph, `role_step.py`, given a different role. The backend starts each negotiation as its supplier's quote arrives, and resumes this graph when the last one ends. The contract drafter joins in stage 6.
- **The negotiation graph** (`negotiation.py`), one run for each supplier, with its own checkpoints. As `Send` branches of the sourcing graph, each would wait for the slowest:

  ```
  send_message → check_outgoing → wait_for_reply (interrupt) → screen_incoming → respond → send_message, final_offer or walk_away
  ```

  - The negotiator's reply is a Structured Output: the message text and the structured offer.
  - A conditional edge chooses the next node in code: the round count, the walk-away limit and the guardrail results.
  - `wait_for_reply` holds only the `interrupt()`, resumed with the answered round's number when the backend says a supplier has replied. The reply itself is read from the backend.
- **The award review** (`award_review.py`) is a swarm: a LangGraph `StateGraph` of its own, with a node for each specialist and its own checkpoints, one run for each review.

  ```
  cost ⇄ supplier_risk ⇄ policy, each to either of the others, or to END
  ```

  - A specialist's answer is a Structured Output: what it found, and either a handover or the conclusion. Its node returns `Command(goto=...)` with the specialist it chose, so the agents choose the route and no supervisor does.
  - Code holds the limits: every specialist before a conclusion, the number of turns and the spending.
  - Each specialist's node is the same subgraph as the other roles', `role_step.py`, whose last step makes the handover.
  - The backend starts a review, builds each specialist's input in `review_input.py`, and checks and records each turn. The sourcing graph doesn't wait for it.
  - We don't use the `langgraph-swarm` package. Its agents hand over as tool calls and share one list of messages, while ours each see different records and save each turn through the app.
- **Each negotiator's input** is built by the backend's `negotiation_input.py`, so the budget and other suppliers' offers never reach the agents. Its target and walk-away prices are worked out for its supplier from the event's limits on total cost.
- **The guardrails:**
  - `check_outgoing` runs the code checks in `outgoing_rules.py` first, then a second model with a Structured Output verdict.
  - `screen_incoming` runs the check for hidden instructions on the screening model. A flagged reply goes to the backend's quarantine, and the graph pauses for a human.
- **Checkpoints.** The graphs save their state after every step with `PostgresSaver` in the same Supabase database, in the `sourcing_agents` schema, with `durability="sync"`, on a shared `ConnectionPool` of at most 4 connections. The agents are synchronous throughout, since async Postgres connections don't work with Windows' default event loop.
- **The models.** `models.py` builds each role's model with `langchain-openai`'s `ChatOpenAI` at OpenRouter's address. Each call's cost comes from OpenRouter's `usage.cost` on the reply. With `MODEL_NAME` set, every buyer agent uses that model. The judge and the Supplier Sim ignore it. OpenRouter chooses between the companies that host a model, and we rule out Google's: there, `meta/muse-ember-1.1` fills Structured Outputs with placeholder words.
- **The tools.** `tool_route.py` chooses the route, and `tools.py` holds the tools and the context they read through `ToolRuntime`: the event, the supplier, the role and the route. The tools fill these in from the context and never take them from the model.
- **Memory.** With `SOURCING_MEMORY_ID` set and a run that isn't an evaluation, `memory.py` gives the graphs `AgentCoreMemoryStore` from `langgraph-checkpoint-aws` as their store. A finished negotiation saves the supplier's behavior and outcome to `("suppliers", <id>)`, and an event's result to `("categories", <name>)`.
- **The improver** (`improver.py`) is a LangChain `create_agent` with tools to read evaluation results, propose a configuration version and run an evaluation. It pauses for a manager's approval with `HumanInTheLoopMiddleware`, and `ModelCallLimitMiddleware` caps its model calls in a round at 20.
- **The AgentCore app.** `entrypoint.py` is a `BedrockAgentCoreApp` with one `@app.entrypoint`. It reads each operation's payload (`resume_event`, `resume_thread`, `resume_review`, `run_evaluation`, `run_improver_round`, `health`) with a Pydantic discriminated union. It answers `{"accepted": true}` at once and runs the work on its own thread, registered with `app.add_async_task`. `identity.py` fetches the credentials on Runtime.
- **Tracing.** Every event is traced in Langfuse, in one session per event, with a span per supplier thread.

### `agents/copilot/`

The category manager's Copilot, built like the other agents and kept apart from them.

- `app_api.py` reaches the backend with the manager's sign-in, through `connection.call_as`.
- `graph.py` is a `StateGraph` with these nodes:
  - the model, and a `ToolNode` that records each step as a card with the app
  - `check_approval`, which checks the manager's approval limit in code
  - `confirm`, which holds only the `interrupt()` behind the confirmation card
  - `award` and `cancelled`
  - `report_criteria`, which writes the criteria table in code
- It saves its state with `PostgresSaver` on the conversation's thread.
- Its memory is `("managers", <id>)`.
- `entrypoint.py` is its AgentCore app.

### `supplier_sim/`

The Supplier Sim, an AgentCore app of its own that never imports from `agents/`.

- **The personas.** `personas.py` reads `data/personas.json`, and `limits.py` gives the scorer each persona's hidden limits.
- **The replies.** `concession.py` computes a persona's next price in code, from its opening markup, concession curve and reservation price, and from every offer so far, which the backend sends with each message. `persona.py` asks the persona model, through the root's `openrouter.py`, to phrase the reply in the persona's style. Code adds the sentence that states the offer, and the model is never given the reservation price. A persona with tricks adds them from its data.
- **Scripted mode.** With `SIM_MODE=scripted`, used in the tests, `scripted.py` replies with fixed text and the computed price, and calls no model.
- **Delivery.** The app takes `deliver_message`, answers `{"accepted": true}`, and posts the reply to the backend's webhook through `webhook.py` with `httpx2`, signed with `SUPPLIER_WEBHOOK_SECRET`.

### `market_data/`

The context layer, an MCP server built with FastMCP from the `mcp` package, stateless with JSON responses.

- **Tools:**
  - `get_commodity_index`, `get_fx_rate`, `get_duty_rate` and `get_freight_rate`, from `data/market/`
  - `lookup_term`, from the glossary
  - `search_policy`, `search_playbook` and `search_clauses`, RAG over pgvector, each answer naming its section ids
- `search.py` queries pgvector, and `embeddings.py` makes embeddings with an embeddings model through OpenRouter. The plan confirms the model and its dimensions.
- **Running it.** `uv run -m market_data` at `http://127.0.0.1:8006/mcp`, and `market_data.server.handler` on Lambda through Mangum.

### `supplier_intel/`

The supplier risk team's MCP server, built the same way.

- **Tools:** `search_suppliers`, `get_supplier`, `get_risk_score`, `get_spend_history` and `get_past_contracts`, from `data/suppliers.json`, `data/spend.json` and the past contracts.
- **Running it.** `uv run -m supplier_intel` at `http://127.0.0.1:8007/mcp`, and `supplier_intel.server.handler` on Lambda.

### `context/`

Data governance's files:
- the procurement policy, about 25 sections
- the negotiation playbook, about 20 sections
- the clause library, about 40 clauses
- the glossary
- 30 past contracts

`npm run seed` splits them by section id, embeds them and loads them into pgvector. Nothing else reads `context/` at run time.

### `dashboard/`

React, Vite and TypeScript (strict).

- **Libraries:** icons from `lucide-react`, charts from `recharts` (the negotiation timeline round by round, the scoreboard's surplus distribution and the baseline comparison), and the Copilot's answers formatted with `react-markdown` and `remark-gfm`.
- **Sign-in.** `auth.ts` is the one module that uses `@supabase/supabase-js`, with `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`.
- **The pages:** Events, Event detail, Supplier profiles, Simulations, Scoreboard, Improvement and Settings, with the Copilot's sidebar on every page.

### `e2e/`

Playwright tests, with stand-ins for the buyer agents' and the Copilot's AgentCore apps, the Supplier Sim (in scripted mode), Supabase Auth and the judge.

### `data/`

The business data the backend starts from: the suppliers, 3 years of spend, the market data, the 12 events (6 marked held out) and the 4 users. The buyer agents never see `supplier_sim/data/`.

### `infra/`

Terraform, described under Deployment.

## Models

All models run through OpenRouter. This is a starting point; the evaluations confirm or replace it, and the choices live in the agents' configuration versions.

| Role | Model | Effort |
|---|---|---|
| Negotiators | `openai/gpt-6-luna` | high |
| Planner, scout, analyst's explanation, award review, contract drafter | `meta/muse-ember-1.1` | default |
| `screen_incoming`, `check_outgoing` | `meta/muse-ember-1.1` | default |
| Supplier personas | `meta/muse-ember-1.1` | default |
| Judge | `deepseek/deepseek-v4.1-flash` (a different family from the negotiators) | max |
| Improver | `openai/gpt-6.1-sol` | medium |
| Copilot | `openai/gpt-6-luna` | low |

## Languages, packages and settings

- **Python 3.12 with uv**, all in the root `pyproject.toml`. The dependency groups hold exactly what each deployed part imports, and `npm run check` checks each one with only its group installed:
  - `server`: the backend on Lambda
  - `runtime`: the buyer agents and the Copilot on AgentCore Runtime
  - `sim`: the Supplier Sim on AgentCore Runtime
  - `mcp`: `market_data` and `supplier_intel` on Lambda
- **Node LTS**, with TypeScript 6.0 until `typescript-eslint` supports 7.
- **Ports on the laptop:**

  | Part | Port |
  |---|---|
  | Backend | 8000 |
  | Buyer agents | 8080 |
  | Copilot | 8081 |
  | Supplier Sim | 8082 |
  | Market Data | 8006 |
  | Supplier Intelligence | 8007 |
  | Dashboard | 5173 |

  `npm run dev` starts them all with `.env`.
- **`.env`** holds:
  - `OPENROUTER_API_KEY`
  - `DATABASE_URL`, the session pooler
  - `SUPABASE_SECRET_KEY`, for seeding users only
  - `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`
  - `SOURCING_API_KEY`
  - `SUPPLIER_WEBHOOK_SECRET`
  - `USER_PASSWORD`
  - `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL`

  Optionally, it also holds `MODEL_NAME`, `SIM_MODE`, `SOURCING_GATEWAY_URL` and `SOURCING_MEMORY_ID`.

  The end-to-end tests set `SOURCING_API`, `BUYER_AGENTS_URL` and `SUPPLIER_SIM_URL` to reach the parts on ports of their own, and `DASHBOARD_DIST` to serve a build of their own. On the laptop, the ports above are the defaults.

## Deployment

- **Everything is Terraform** (1.10 or later, with the AWS provider 6.x) in `infra/`, in one region, every resource tagged `project = sourcing-desk`.
  - State is kept in S3 with native locking (`use_lockfile = true`), in the bucket that `infra/bootstrap/` creates.
  - There's one module per part: `lambda`, `runtime`, `gateway`, `memory` and `identity`.
  - The coding agent runs `fmt`, `validate` and `plan`, and the student runs `apply` and `destroy`.
  - Where the provider has no resource for an AgentCore feature, a script in `infra/scripts/` uses the AWS CLI, and `infra/README.md` says so.
- **Packaging.** `npm run build` builds the dashboard into `dashboard/dist`, which the backend serves beside `/api/`. Each package is installed for Linux on arm64 and Python 3.12 with `uv export --only-group <group>`, then `uv pip install --target ... --python-platform aarch64-manylinux2014 --python-version 3.12 --only-binary :all:`. `infra/scripts/package.mjs` zips each package, and Terraform uploads the zips to S3 with their hashes.
- **The backend** is a Lambda function on arm64, `backend.main.handler` through Mangum with the startup hook off, behind a Function URL with no AWS auth, since the app checks every request itself.
  - Its environment: `DATABASE_URL` on the transaction pooler (port 6543), `VITE_SUPABASE_URL`, `SOURCING_API_KEY`, `SUPPLIER_WEBHOOK_SECRET` and the three runtimes' ARNs.
  - Its role may call `bedrock-agentcore:InvokeAgentRuntime` on those runtimes.
  - On Lambda it opens a connection per request (SQLAlchemy's `NullPool`), with prepared statements off (`prepare_threshold=None`), as the transaction pooler needs.
- **Market Data and Supplier Intelligence** are Lambda functions behind Function URLs with `AWS_IAM` auth, which only the Gateway's role may invoke. Market Data's role may read the database for RAG.
- **AgentCore Runtime** runs three runtimes from the code zips: `sourcing_buyer`, `sourcing_copilot` and `sourcing_supplier_sim`.
  - Each has its own role: the buyer and the Copilot may call the Gateway and use the Memory, and the Supplier Sim may do neither.
  - Each runtime fetches its secrets from AgentCore Identity on its first request: `OPENROUTER_API_KEY` and `DATABASE_URL` (transaction pooler), plus `SOURCING_API_KEY` for the buyer and `SUPPLIER_WEBHOOK_SECRET` for the Sim.
  - Terraform sets their other settings as environment variables: `SOURCING_API`, `SOURCING_GATEWAY_URL` and `SOURCING_MEMORY_ID`.
- **AgentCore Gateway** has three targets:
  - `sourcing-app`, the backend's OpenAPI document, with the agents' key from an API key credential provider
  - `supplier-intel` and `market-data`, the Lambda functions

  The agents sign their requests with SigV4 using their runtime's role. The Cedar Policy is attached to the Gateway:
  - `send_supplier_message` is refused above the walk-away price or below the floor
  - suppliers on the blocked list are refused
  - no agent identity may award a contract
- **AgentCore Memory** is one memory, `sourcing_memory`, with a Semantic strategy on `/suppliers/{actorId}/` and `/categories/{actorId}/`, and a User Preference strategy on `/managers/{actorId}/`.
- **AgentCore Identity** holds every secret, put there by `infra/scripts/secrets.mjs` from `.env`. No secret is a Terraform variable or appears in state.
- **Logging and cost.** CloudWatch log groups keep 7 days. There's no VPC, no NAT Gateway and nothing always on.
- **Teardown.** `terraform destroy` in `infra/` removes everything. Afterwards, `aws resourcegroupstaggingapi get-resources --tag-filters Key=project,Values=sourcing-desk` should list nothing. Supabase, OpenRouter and Langfuse are not in Terraform.
