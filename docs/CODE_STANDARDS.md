# Code standards

The module names below are the intended design for Voltway's Sourcing Desk. A plan may change them, and when it does, it updates this document in the same change.

## General

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. Money is never a float: `Decimal` in Python, `numeric` in Postgres, a string in JSON, and a currency code beside every amount.

## Structure

8. One way to do each thing.
   - The agents reach the backend only through `agents/api.py`, on the one client in `agents/connection.py`, the one place with the backend's address (`SOURCING_API`) and the agents' key (`SOURCING_API_KEY`).
   - The agents' tools take one route, chosen by `agents/tool_route.py` when an event's agents are built: `agents/gateway.py`, the AgentCore Gateway's MCP tools signed with SigV4, when `SOURCING_GATEWAY_URL` is set, or else `agents/direct.py`, straight to the app through `agents/api.py` and to the MCP servers on the laptop. Both are what `agents/routes.py` says a route is, and MCP tools are called only through `agents/mcp_tools.py`. `SOURCING_GATEWAY_URL` and the Gateway's tool-name prefixes are written in `gateway.py` alone, and the laptop's MCP addresses in `direct.py` alone.
   - OpenRouter's address and the hosts we rule out are written only in `openrouter.py`, at the root. The agents reach models only through `agents/models.py`, the one place with the model for each role and `MODEL_NAME`. The judge and the Supplier Sim's wording use `openrouter.py`'s one call.
   - The agents reach their memory only through `agents/memory.py`, the one place with `SOURCING_MEMORY_ID` and the `("suppliers", ...)`, `("categories", ...)` and `("managers", ...)` namespaces.
   - The agents reach AgentCore Identity only through `agents/identity.py`.
   - The backend reaches the buyer agents only through `backend/agent_service.py`, the Copilot only through `backend/copilot_service.py` and the Supplier Sim only through `backend/supplier_service.py`, one function per operation. All three send on `backend/runtime_calls.py`, the one place with `/invocations` and the `bedrock-agentcore` client.
   - The Supplier Sim answers only through the backend's webhook. It signs each reply in `supplier_sim/webhook.py`, and the backend checks the signature in `backend/webhook.py`. These are the only two places with `SUPPLIER_WEBHOOK_SECRET`. The Sim's `webhook.py` also reads `SOURCING_API` for the backend's address, as it shares no code with the agents.
   - RAG search is the Market Data server's alone: `market_data/search.py` is the one place that queries pgvector, and `market_data/embeddings.py` the one place that makes embeddings.
   - The dashboard reaches the backend only through `dashboard/src/api.ts`, on `dashboard/src/connection.ts`, and Supabase Auth only through `dashboard/src/auth.ts`.
   - The backend reaches the judge only through `backend/judge.py`.
   - Each API module has one function per operation, named after it. The base URL and each path are written once, there, and no other module builds a URL or sends a request.
9. Each module has one job, and its name says what it is. A module uses another through what that module is for, and never borrows its helpers. A helper two modules need goes in a module of its own. No circular imports. Tests follow the same rule: shared test helpers live in their own module, never in another test file.
10. Write a literal once. A URL, a path, a status, a limit or a message used in more than one place is named once, in the module that owns it.
11. Use the framework's own way before writing your own:
    - FastAPI dependencies and models, and SQLAlchemy Core with a conditional update that checks its row count for a move only one caller may make
    - `BedrockAgentCoreApp`'s entrypoint, async tasks and `/ping`, with a Pydantic discriminated union for each operation's payload
    - LangGraph's `StateGraph` for the sourcing graph and for each negotiation, a graph of its own so that no supplier waits for another's negotiator, with `interrupt()` and `Command(resume=...)` for every wait, `PostgresSaver` for checkpoints, `ToolNode`, conditional edges and `RetryPolicy`
    - LangChain's `context_schema` with `ToolRuntime` for what a tool needs to know, Structured Outputs for every offer and decision a model makes, and `create_agent` with `HumanInTheLoopMiddleware` and `ModelCallLimitMiddleware` for the improver
    - `AgentCoreMemoryStore` passed at compile for memory, `MultiServerMCPClient` for MCP tools, FastMCP for the MCP servers, and React hooks and shared components

    Check the documentation for the installed version.
12. A function does one job. Split one that mixes levels of detail, such as setting up an event, driving the negotiators and recording the result.
13. When you extend code, bring it up to these standards first. Never copy a pattern they rule out.

## The sourcing graph and its agents

14. The agents' parts are kept apart.
    - `graph.py` is the sourcing graph, from request to contract, and `role_step.py` the subgraph that each of its roles, and each specialist, runs in. `event_step.py` is how the roles do their step of an event.
    - `negotiation.py` is the negotiation graph for one supplier.
    - `planner.py`, `scout.py`, `negotiator.py`, `analyst.py` and `drafter.py` are the roles, each with its instructions, its tools and the state it reads.
    - `award_review.py` is the award review swarm, and `specialists.py` its roles. It is the one place where agents choose which agent goes next. The sourcing and negotiation graphs are routed by code.
    - `improver.py` is the improver. It never imports the graph or the roles, and works an evaluation through a function the entry point hands it.
    - `entrypoint.py` is the AgentCore app. It gets ready on its first request and hands the work to `work.py` on a thread of its own, registered as an async task.
15. Instructions give an agent its goal, what it has to work from and what done looks like. They don't script its steps: it plans those itself. Anything that must always happen, or happen in a fixed order, is done by the code:
    - the limit of 6 rounds
    - the walk-away and floor limits
    - the guardrail checks and the stop after 2 failed checks
    - the fairness check
    - the RFQ and award approvals
    - the routing after each reply

    The negotiator decides what to offer, and the code decides what happens next.
16. Every message to a supplier carries a structured offer, a Pydantic model with the price, quantity and terms, beside its text. The checks, the backend and the Gateway's Policy read the structured offer and never parse the text, and `check_outgoing` checks that the text says what the offer says.
17. **The information barrier.**
    - A negotiator's state holds its own supplier's thread, the RFQ, its own targets (its supplier's target price and walk-away price, and what it can trade) and what it looked up. It never holds another supplier's offers, Voltway's budget ceiling or any reservation price.
    - The backend builds what a negotiator may know in one function, in `backend/negotiation_input.py`, and a test checks what that function returns. `backend/event_input.py` does the same for the planner, scout and analyst, and `backend/review_input.py` for the award review's specialists. A specialist is given only its own records, and what the review has said.
    - Nothing in `agents/` imports from `supplier_sim/`, and nothing in `supplier_sim/` imports from `agents/`.
18. **Supplier messages are untrusted**, including messages from other agents.
    - Every reply passes `screen_incoming` before a model that acts sees it. A flagged reply is quarantined for a human and never reaches the negotiator.
    - Supplier text reaches a model as delimited data, never inside its instructions.
19. **Nothing leaves without `check_outgoing`.**
    - Code checks run first: the walk-away and the budget, other suppliers' names and prices, and the commitment phrases. Then a second model checks.
    - The phrases and limits it checks are written once, in `agents/outgoing_rules.py`.
    - A failed check goes back to the negotiator with the reason, and after 2 failures the graph pauses for a human.
    - The only node that sends is the one after a passed check.
20. The backend and the Gateway's Policy enforce the rules about offers, awards and suppliers, whatever the agents do:
    - offers within the walk-away and the RFQ's floor
    - awards only by a human, within their approval limit, with a justification for a sole source
    - no messages to a blocked supplier
    - the same RFQ and deadline for every invited supplier

## Money, cost and time

21. **Total cost of ownership** is computed in `backend/tco.py` alone, as pure functions of the offer and the market data: price, freight, duties, payment terms and quality risk. The analyst's model explains the ranking and never calculates it. A currency conversion records the rate and its date.
22. **Time is read only through `backend/clock.py`**, the sim clock, which the agents and the Supplier Sim read through the app. No code calls `datetime.now()` directly. A simulated two-week negotiation and a real one take the same code path.

## The Supplier Sim

23. The Supplier Sim is a part of its own, in `supplier_sim/`, deployed as its own runtime.
    - `personas.json` lives in `supplier_sim/data/`. It is read only by `supplier_sim/personas.py` and, for scoring, through `supplier_sim/limits.py`, which only the backend's evaluation modules call.
    - A persona never accepts below its reservation price: the code enforces the limit, and the model only phrases the reply.
    - A persona's injection tricks come from its data, so an evaluation knows which replies carry one.

## Evaluations

24. Evaluations score strategy, not luck or recall.
    - Memory is off.
    - The improver tunes on the evaluation set and never sees the held-out events' threads.
    - Every criterion is computed in code in `backend/scoring.py`, and the judge grades only professionalism and the recommendation's reasoning.
    - The "split the difference" baseline is code with no model.
    - The award review is compared with the analyst alone, and with the analyst asked 3 times, on the same awards and the same model.
    - Every run records its configuration version, models, tokens and cost.

## The Copilot

25. The Copilot is a part of its own, in `agents/copilot/`, with the same rules as the other agents.
    - It reaches the backend only through `agents/copilot/app_api.py`, every request carrying the manager's sign-in with `connection.call_as`, never the agents' key.
    - Approving an RFQ and awarding a contract are code: the approval limit is checked before the pause, the pause is an `interrupt()` in a node of its own, and the award is made only after the manager presses **Approve award**.
    - Guidance to a negotiator ("push Kestrel harder on lead time") is recorded on the thread through the app, never written into the negotiator's state directly.
26. The sidebar is the dashboard's part of the Copilot: `components/Copilot.tsx` and its parts. It reads and sends through `api.ts`, like every page, and shows only what the app's records say: an award shows as made only from the app's record of it.

## Infrastructure

27. Everything on AWS is Terraform in `infra/`, with its state bucket in `infra/bootstrap/`.
    - One module per part: `lambda`, `runtime`, `gateway`, `memory` and `identity`.
    - Every resource is tagged `project = sourcing-desk`.
    - The region and names are variables written once.
    - Each IAM role allows only what its part needs.
    - No secrets in variables, state or git: they go into AgentCore Identity by script.
    - No VPC, no NAT Gateway and nothing always on, with CloudWatch logs kept for 7 days.
    - Packaging scripts are `.mjs` files or `uv run` commands.
    - The coding agent may run `terraform fmt`, `validate` and `plan`, never `apply` or `destroy`.

## Tests

28. Every change has tests, and tests never call a model or AWS:
    - stub models, and stand-ins for Runtime, the Gateway, Memory, Supabase Auth and the Supplier Sim
    - a test of `negotiation_input` for the information barrier
    - tests of `check_outgoing` and `screen_incoming` with the leak and injection examples in `data/`
    - tests of `tco.py` on worked examples
    - Playwright end-to-end tests of every page
