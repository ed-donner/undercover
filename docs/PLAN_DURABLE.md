# Durable approvals and claim work

Build the durable-state change in six phases. Follow the style of `labs/week2day3.ipynb`: the claim worker becomes a hand-written LangGraph graph with explicit state, nodes and edges; Postgres checkpoints each step; `interrupt()` pauses an approval; and resuming uses the same thread. Keep the queue dispatcher on `create_agent`. Bring the payout rules and Langfuse tracing in first, then move persistence to SQLAlchemy Core with SQLite for tests and Supabase Postgres when `DATABASE_URL` is set. The backend remains the source of truth for eligibility, decisions and payments.

The brief's sidenote: read `labs/week2day3.ipynb` and build in the same style as the lab. Where the lab and brief differ, follow the brief. In particular, keep the brief's schema name `undercover`, its service boundary, and its resume and idempotency rules; do not add the lab's optional payout rejection challenge.

## Phase 1: Payout rules and Langfuse tracing

Port the payout calculation from `labs/week2day1_payout.py` into the backend, using the approval limit in `data/company.json`. Expose it as a backend operation with an `operation_id`, one-line docstring and required inputs. Add an agent tool that calls this operation, and update the claim instructions to use the calculation for approved claims. Configure Langfuse from environment keys and create one session for each claim/thread so traces before and after a pause share that session. Keep model-free tests isolated from Langfuse and the network.

- [x] Backend tests cover payout caps, covered benefits and line calculations, other-party reimbursements, and whether the result needs sign-off; the approval threshold comes from company settings rather than a duplicated constant.
- [x] Agent stub-model tests verify approved payout work calls the backend payout operation and that the claim agent has no payment tool.
- [x] Trace tests with a stubbed Langfuse client verify the session is named from the claim and thread and is reused for subsequent work on that thread.
- [x] `uv run pytest -q` passes without `.env`, Supabase, Langfuse or model access; the payout route has an operation ID, one-line docstring and no optional inputs.

## Phase 2: SQLAlchemy Core and Supabase persistence

Replace the in-memory SQLite-specific payload storage with SQLAlchemy Core tables and queries shared by SQLite and Postgres. Use SQLite by default for tests and when `DATABASE_URL` is absent; when present, connect to the Supabase session pooler and set Postgres `search_path` to `undercover`. Keep application tables and future checkpointer tables in that schema, cap each process at four connections, and make seeding repeatable on either database. Do not load evaluation records.

- [x] Backend tests use SQLite with no network and verify seeded claims, policies, customers, plans, company settings, runs, decisions, sign-offs and payments behave as before.
- [x] Repeated seed calls restore operational data and reset operational claim/run state on SQLite without creating evaluation records.
- [x] Database configuration tests verify SQLite is selected without `DATABASE_URL`, Postgres schema configuration is selected with it, and the configured pool uses no more than four connections per process.
- [x] API tests verify existing operation IDs, one-line docstrings and required inputs remain valid after the storage migration.
- [x] `uv run pytest -q` passes with `.env` unavailable.

## Phase 3: Claim graph, checkpointing and safe payment

Replace only the per-claim `create_agent` worker with a synchronous hand-written LangGraph graph. Define claim state and model/tool, decision, approval and payment nodes; preserve progress recording, model refusals returned to the model, and the 30-call ceiling. Use a synchronous Postgres checkpointer against the same database/schema and invoke with `durability="sync"`. The graph asks the backend whether approval is needed, pauses with `interrupt()` when required, and routes every approved claim through its payment node. The backend remains responsible for enforcing the configured threshold and payment eligibility. Make repeated matching decisions and payments return the existing claim as success, while rejecting a different decision after a claim is decided.

- [x] Stub-model tests verify the graph records activity and a decision, returns tool refusals to the model, stops after at most 30 model calls, and makes no model calls in ordinary backend tests.
- [x] Graph tests verify an at-or-under-limit approval reaches payment directly and an over-limit approval interrupts before payment with decision and thread state preserved.
- [x] Resume tests verify handler input resumes the same graph thread, transitions through in-progress, pays once, and stores the sign-off handler and timestamp with payment.
- [x] Restart simulation verifies a claim stopped after initial graph steps resumes at the next saved step with the same attempt count and one decision; an actual agent error resets the claim for a fresh attempt as today.
- [x] Idempotency tests verify a repeated identical decision or payment returns the claim as already complete, a conflicting decision is refused, and no claim can be paid twice or above its approved amount.
- [x] Backend tests verify the payment guard blocks every over-limit payment without sign-off regardless of graph behavior.

## Phase 4: Agent service, backend handoff and queue recovery

Add a small synchronous agent web service on port 8002 by default, configurable with `UNDERCOVER_AGENT`. The backend saves sign-off before making a non-blocking request to resume the graph; an unavailable service must not undo sign-off. Make `npm run dev` start backend, dashboard and agent service on Windows, and keep `uv run -m agent` as the queue CLI. A queue run must first resume claims left stopped or signed off while the agent was away, then process its remaining work; a stopped run is completed on the next run. Preserve the existing bounded retry behavior for actual failures.

- [x] Agent service tests verify its resume endpoint continues a saved thread and does not start a new attempt.
- [x] Backend tests verify sign-off is persisted before agent notification, notification is non-blocking, and sign-off remains recorded if the service is unavailable.
- [x] Queue tests verify startup resumes interrupted claims and signed-off claims before new work, does not count a resume as a new attempt, and completes a previously stopped run.
- [x] The existing CLI tests still cover full, capped and named claim runs, and a failed claim goes back to a fresh attempt rather than resuming stale state.
- [x] A Windows-compatible `npm run dev` configuration starts all three services, with `UNDERCOVER_AGENT` override and default `http://127.0.0.1:8002`.

## Phase 5: Handler dashboard and end-to-end resume

Change the sign-off dashboard flow so it records the handler's sign-off and the agent then resumes and pays. Show the claim as in progress between sign-off and payment, and show the paid amount, handler and time when payment is recorded. Do not add payout rejection. Add an end-to-end stand-in agent service on port 8003 so browser tests never call the service started by `npm run dev`.

- [x] Dashboard tests verify sign-off shows a pending/resuming state and refreshes to the paid claim with handler and timestamp; existing queue, detail and instruction behavior remains covered.
- [x] E2E tests run with a stand-in agent service on port 8003, exercise an over-limit sign-off through resume and payment, and assert payment is visible within five seconds.
- [x] E2E tests verify no real agent service or model is called, and payment cannot appear before sign-off for an over-limit claim.
- [x] `npm run check:ts` and `npm run e2e` pass with the agent-service stand-in and no external services.

## Phase 6: Documentation and operational verification

Update `docs/SPEC.md` queue-work section while leaving its Rules unchanged. Update `docs/TECH_STACK.md`, `docs/PROCESS.md` where commands and checks change, and `docs/STATUS.md` to explain the three services, SQLite test mode, Supabase setup/reseed, durable CLI recovery and sign-off journey. Run the complete checks with `.env` moved out of the way. Then verify live Supabase and Langfuse behavior only when performing an explicitly capped real-model run.

- [x] `npm run check` passes with external service credentials stripped from the Python test process and with the E2E stand-in; `.env` was not moved, so the full no-`.env` scenario remains to be checked.
- [ ] Following `docs/STATUS.md` on Windows starts backend, dashboard and agent service; the dashboard loads and sign-off resumes payment through the service.
- [ ] After reseeding Supabase, a real-model run capped at five claims processes five claims; any such run is preceded by reseeding and uses `uv run -m agent --limit 5`.
- [ ] A killed mid-claim run resumes from its last saved step with unchanged attempts and one decision; a held claim's Langfuse session contains traces before and after sign-off.
- [ ] A dashboard sign-off records the handler and time and reaches paid status within five seconds; Supabase `pg_stat_activity` shows no more than 12 `postgres` connections during the live run.
- [ ] Supabase table inspection and Langfuse API verification confirm the expected `undercover` tables/checkpoints and shared held-claim session.
