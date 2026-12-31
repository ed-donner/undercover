# Status

## Bug-fix plan (in progress)

Reset invalidates old summary/item publications, revokes the backfill lease,
and transactionally records selected customer, summary task IDs and item
revision in a cleanup outbox. The API reports cleanup as pending and handlers
can inspect `GET /api/claims/{id}/memory-cleanup`. Publisher leases are
renewed before each external write; reset cleanup waits for active publishers
and blocks newer writes until it finishes. Old workers cannot renew after
reset, and stale acknowledgements remain fenced.

The reset failure `column "summary_task_ids" ... does not exist` came from an
older PostgreSQL `memory_cleanup_tasks` table: `CREATE TABLE IF NOT EXISTS`
does not add columns to a table that already exists. Startup now adds the
missing `summary_task_ids` and `item_revision` columns before serving requests.
Restart the backend to run this schema migration. Older outbox rows that
predate the generation snapshot remain pending: the reconciler refuses to
guess which artifacts they belong to, so an operator must review them rather
than allowing cleanup to delete unrelated or newer memory.

`uv run -m agent.reconcile` processes cleanup locally. Runtime deployments can
receive the `reconcile_memory` operation, triggered after reset and publisher
release when `UNDERCOVER_AGENT_RUNTIME` is configured. Cleanup deletes only
the selected claim's versioned S3 objects, legacy summary key, and matching
S3 Vectors; it paginates results, batches deletes and leaves partial or
unidentifiable cleanup pending with a safe error label. A later reconciler run
retries pending work. There is no periodic Runtime retry; invoke reconciliation
again if it fails or its lease expires. Cleanup and embedding operations may
incur AWS request charges.

To retry against a deployed AgentCore Runtime manually, run from its configured
AgentCore project directory:

```sh
agentcore invoke --runtime agent --payload '{"operation":"reconcile_memory"}'
```

The AgentCore role synthesis includes S3 version list/read/delete permissions
and S3 Vectors `ListVectors`, scoped to the configured memory bucket, claim
object prefixes and indexes. This is verified offline only; no AWS resource
was created, changed or deployed. Older item data whose generation cannot be
identified safely remains pending for operator review. Updates to the backend
and agent must be rolled out together; old readers could bypass reset markers.

Static-export detail routes now use the queue export as a shell only for
arbitrary claim/evaluation paths; missing assets and unknown API routes keep
their 404 behavior. Activity, progress and scoreboard deep links, refresh and
browser history are covered by `npm run e2e:static`, including light/dark mode
at a narrow viewport. The improver client preserves HTTP status and
sanitized request/body-shape context for malformed error responses. The
provided Runtime trace identifies a failed stop check fetching the round, but
its final HTTP status/body and the separate capability-release cause are not
available; the original incident's root cause is not claimed as fixed.

Verification: `npm run check:python` passed (521 tests, 17 skipped, 85.73%
coverage), and `npm run check:ts` passed (115 Vitest tests). The full
`npm run check` then stopped in the Runtime package tests: the static-policy
test `static policy does not grant broad Gateway access` expects an empty
policy, but the existing local `runtime/policy.json` contains policy
statements. The file was already modified and is preserved; do not replace it
just to make the test pass. Cypress (8), standard Playwright
(23), durable Playwright (2), static-export Playwright (7), the dashboard
build, Lambda packaging (38.44 MiB), and focused Runtime IAM helper tests (3)
passed separately. Server and context imports also passed. PostgreSQL
integration tests were skipped because `POSTGRES_INTEGRATION_TEST_URL` is
unset. Live Gateway, S3, S3 Vectors, Runtime and deployment behavior remain
unverified.

AWS Gateway and memory clients default to `eu-north-1`; set `AWS_REGION` to
use another region consistently. Changing the setting does not move existing
AWS resources. Restart running agent processes and notebook kernels after changing it.
The Day 4 Runtime lab writes non-secret agent settings to `agentcore/.env.local`
for CDK to forward. The Runtime entrypoint and scoped S3 memory grants are under
offline integration; live deployment remains unverified. Langfuse credentials
are not forwarded by that lab.

## Runtime plan (in progress)

The local agent service can accept a claim ID for a saved sign-off resume,
check for an interrupt and read the handler's answer from the backend. A paid,
interrupted graph now continues to its pending summary-memory task without
paying again. A failed post-sign-off dispatch leaves the payment intact and
logs a warning; the summary remains pending until a successful resume or
reconciliation. Evaluation approvals end without waiting for sign-off or
making a payment. Focused offline graph, service, workflow and item-capture
tests pass, as does the durable rejection Playwright scenario. The Runtime
package, its scoped IAM synthesis, and a local health check using an in-memory
checkpointer pass offline. Send-back now
retains decision history and a required note, clears the proposal, and leases
claims for resumption or stale recovery by a dispatch. Pending summary tasks
are withheld until a decline is final or an approval is paid, and replaced if
the decision is sent back.
The dashboard shows sent-back decisions and stopped-work reasons. The
AgentCore entrypoint, invocation transport and database-backed global work
leases are implemented. An earlier isolated reproduction accepted a stale
worker's decision after another worker took over; per-claim capabilities now
reject stale decisions and payments in SQLite and PostgreSQL tests. Integration
and live verification remain in progress. A persisted review lock now prevents
sign-off or send-back until the agent has saved its interrupt; a premature
review receives 409 and can be retried. If a worker stops before acknowledging
the checkpoint, the lock remains and an operator can restart that claim through
`POST /api/claims/{id}/run` or `uv run -m agent.worker <claim-id>` after its
previous ownership is released or expires. The restarted worker uses the
saved thread. A retry may incur model charges if it has to continue the graph.
PostgreSQL tests cover interruption both before and after checkpoint saving.
Existing awaiting-review claims made before this lock was introduced need
their saved interrupts checked during a quiesced rollout; they are not
automatically locked by the migration. In-memory checkpoints do not have the
PostgreSQL ownership fence. Existing item snapshots without a
matching persisted screening fingerprint are withheld until screened again;
preserving all previously searchable item memories therefore remains unmet.
Gateway payment uses a changed contract that needs a coordinated Gateway target
update and verification.
The regular demo dispatcher completed a 25-claim scripted run offline.
Ten PostgreSQL integration tests, including concurrent work acquisition,
sign-off versus send-back, and stale decision/payment rejection, passed against
a disposable local PostgreSQL 16 container. Nine checkpoint and memory-fencing
tests also passed, including their PostgreSQL cases. Live AWS checks have not been run.
Do not deploy the partial Runtime build.

The full `npm run check` passed before the direct-recovery and review-lock fixes:
490 Python tests passed (12 skipped), as did TypeScript, isolated package
checks, eight Cypress tests, 23 Playwright tests and two durable Playwright
tests. After the direct-recovery fix, Ruff, Pyright, 85 focused Python tests
and five relevant Playwright tests passed. Direct recovery reuses the saved thread and
refuses recovery when no thread is available. The payout assertions check
the net amounts after deductibles.
After the review-lock fix, `npm run check:python` passed with 496 tests and
15 skips, all 13 disposable PostgreSQL integration tests passed,
`npm run check:runtime` passed, and both durable Playwright tests passed.
No AWS resources were created or changed.

## Claimed-item memory plan

The separate item store and a durable post-screening item outbox are implemented
and tested offline. Screened live claims queue their item snapshots before the
decision; a failed write stays pending for `uv run -m agent.reconcile`.
Screened-out, unchecked and evaluation claims do not queue or search items.
The claim graph retrieves earlier items for the same customer before the model
decides, with customer-bound follow-up search tools. Searches are approximate;
category and claimed-amount bounds are checked separately. PostgreSQL
integration requires a disposable test URL.
`UNDERCOVER_ITEM_MEMORY_INDEX`
selects a separate existing S3 Vectors index and requires all five existing
`UNDERCOVER_MEMORY_*` settings. The item index must use the same embedding
model, dimension and distance metric as the configured endpoint. The agent
role needs S3 read/write/delete on the dedicated customer item prefix,
S3 Vectors put/query/get/delete on the item index, and SageMaker endpoint
invocation; these permissions do not replace customer authorization.
Superseded published snapshots are removed; failed unpublished snapshots may
leave unreachable objects and vectors and need a future safe cleanup process.
No live AWS resources have been created or tested for this feature.
Offline tests cover a two-claim decision, separate summary and item indexes,
customer isolation, screening, recovery and the handler activity warning.
Python and TypeScript checks, isolated server/context imports and Cypress
component tests passed. `npm run check` stopped at two existing Playwright
assertions expecting gross rather than net payouts ($420 vs $370 and $3,800
vs $3,750). The separately run durable suite has one matching $3,800 vs
$3,750 failure. Seven PostgreSQL integration tests were skipped without a
disposable `POSTGRES_INTEGRATION_TEST_URL`; live AWS/model verification remains
separate.

Historical claims are **not automatically backfilled**. With the backend
running and the agent API key, OpenRouter screening credentials, and all memory
settings configured in `.env`, an authorized operator can explicitly run a
small batch:

```sh
uv run --env-file .env -m agent.item_backfill --limit 5 --confirm-costs
uv run --env-file .env -m agent.reconcile
```

Screening can make up to three paid model calls per claim; reconciliation can
incur embedding, S3 and S3 Vectors charges. The batch limit is 1-50. The
backfill output reports `queued`, `empty`, `flagged`, `failed`, `remaining`
and `pending_items` counts; pending items include normal claim work, not only
backfill. Re-run batches and reconciliation as needed. Failed claims are
retried, but flagged and empty claims are not automatically reconsidered.
A 30-minute exclusive lease prevents overlapping backfills; an interrupted
process may need to wait for expiry. Successfully screened items become
searchable only after reconciliation succeeds. Historical coverage remains
incomplete until the operator has processed and reconciled the eligible
claims, and flagged or failed claims remain excluded.

## Customer identity plan (in progress)

The handler-only customer-identity API, queue column and claim detail panel are
implemented. Focused API, dashboard, Cypress and customer Playwright tests pass;
both pages were checked in light and dark mode at a narrow width. PostgreSQL
verification was skipped without a disposable test URL. `npm run check` fails
in two existing Playwright payout assertions that expect gross amounts instead
of payments after the current $50 deductible; the durable suite has the same
issue in one test.

## Context plan (in progress)

Done and tested offline: the context MCP server, documents/plans seeded into the
database, the section-14 decision record (calculation match, maker, manual
version), the Gateway hold route, and the agent's context tools, Gateway route
and refusal handling (stand-in tested), plus the Phase 4 agent memory (S3 store,
queued tasks, save node, `search_memory`, `agent.reconcile`), all tested with stub
AWS clients. The dashboard shows a "Context used" panel with file, system, owner and review
date, the decision maker, manual version and calculation, and a Gateway-refusal
notice on held claims (component tests only; Playwright not run). `npm run seed`
reloads the database from `data/` and `context/`. `labs/week3day3.ipynb` Part 4-6 now use the S3 memory with SageMaker
(`labs/week3day3_memory.py`, offline-tested with stub clients). Not done: Playwright/Cypress runs
and any live Gateway/AWS/SageMaker check.
The Day 3 lab can create a tracked SageMaker execution role and serverless TEI
endpoint with a pinned model revision; its opt-in memory teardown removes the role.

## Week 3 S3 memory replacement

The S3 memory replacement is implemented and tested offline, but has not been
verified on live AWS. Both the Day 3 lab and the Day 4 Runtime lab describe
the S3-based stores. See `docs/MEMORY_S3.md` for limitations and remaining
work.

## Secure plan

The four security phases in `docs/PLAN_SECURE.md` are implemented: API-key
protection, hidden-instruction screening, the restricted agent OpenAPI
document, atomic sign-off payment, static dashboard hosting and Lambda
packaging support. Focused automated coverage also verifies screening,
CLM-1901 exclusion from evaluations, payment ordering, static route fallback,
Supabase URL configuration and no-second-payment resume behavior. Live AWS,
Supabase and real-model checks remain environment-dependent. Server-side
authentication uses `SUPABASE_URL`, falling back to
`NEXT_PUBLIC_SUPABASE_URL`; `VITE_SUPABASE_URL` is not required.

The pilot plan (`docs/PLAN.md`) is done: all six phases.

- `backend/`: FastAPI with PostgreSQL/Supabase from `DATABASE_URL`, seeded from `data/` at startup. Agent requests require `UNDERCOVER_API_KEY`; reads accept the key or a signed-in handler. A payout over $1,000 puts the claim in `waiting_for_sign_off`, and handler sign-off records payment atomically. `settings.py` picks local, development or production from `APP_ENV`; application startup fails if `DATABASE_URL` is absent`
- `backend` also has `run_agent` (`POST /api/claims/{id}/run`) and `get_approval_limit`. `backend/demo_app.py` supplies scripted individual-claim and backend-owned dispatch workers without a model provider.
- `agent/`: individual claims use the checkpointed LangGraph in `agent/graph.py`, with policy and manual lookups through the context layer and traceable source reads. The AgentCore-compatible app is served locally on port 8080 by `npm run dev:agent`. The backend creates dispatches and sends their IDs and lease tokens to the app. The command-line queue uses backend-owned dispatches; when handler authentication is enabled it needs a signed-in handler's access token in `UNDERCOVER_HANDLER_ACCESS_TOKEN`. `agent/standin.py` supplies a deterministic, no-model claim agent for durable browser tests.
- `dashboard/`: Next.js (App Router, TypeScript), brand fonts and colors, light and dark mode. When Supabase browser variables are configured, `AuthGate` requires a session, `AuthPanel` signs handlers in with email and password, `lib/api.ts` sends the bearer token, and `UserMenu` signs out. The dedicated `/login` page shows the handler login or a clear configuration message; the client accepts `NEXT_PUBLIC_SUPABASE_*` and the lab-compatible `VITE_SUPABASE_*` names. Pages: the claims queue (`/`, status filter and counts, plus approved, declined and referred pie charts grouped by policy wording category; hover a slice for its exact percentage), a claim (`/claims/{id}`: story, items, documents, policy, history, decision, sign-off and payment, live agent activity that polls while the agent works, the policy wording and claims manual sections the agent explicitly read, a Run agent button on waiting claims, and Sign off and pay with a handler picker on claims waiting for sign-off), the read-only agent instructions (`/instructions`), the scoreboard (`/scoreboard`), configuration (`/configuration`), settings (`/settings`) and improvement rounds (`/improvement`: durable round status, history, start/stop controls and proposal approval or rejection). The current-run panel also shows a persisted run activity feed covering coordinator and claim-worker events. `lib/api.ts` is the typed API client
- The swarm evaluation slice now seeds held-out answer keys into dedicated
  tables, creates isolated evaluation claim copies with new IDs, excludes those
  copies from the queue and dispatch discovery, calculates persisted scoreboard
  measures, and exposes `/scoreboard` with evaluation detail and claim
  comparisons. Evaluation copies cannot be signed off or paid. A handler can
  stop a running evaluation from the scoreboard; `/evaluations/{id}/stop`
  requires a handler, is idempotent, and `execute_evaluation` polls the
  backend's live status between claims so a stop halts further launches
  within one poll interval. Both `agent/service.py`'s dispatch and evaluation
  background loops are recovered on startup: any queue run or evaluation
  left `running`/`planned` after an interruption is paused or stopped so a
  subsequent dispatch/evaluation start can resume cleanly.
- The dispatcher (`agent/dispatcher.py`) retries a transient model failure
  (rate limit or timeout) up to three times from the claim's own checkpoint
  with a short backoff, leaving the claim `in_progress` rather than failed if
  retries are exhausted; a non-transient failure gets one immediate retry in
  the same dispatch before falling back to the existing retry/failure
  bookkeeping and circuit breaker.
- The queue, held-out, harder and even-harder evaluation decision files include
  item-level reasons and approved amounts; existing evaluation scoring remains
  based on decision and payout.
- The Week 2 Day 5 lab reports item-level policy mismatch and missing-item
  metrics, using JSON-compatible numeric scores in improver evaluation results.
- When an LLM or inference provider fails, the claim is marked **Error** with a handler-appropriate failure reason (the full exception detail is logged to the process log and, when configured, Langfuse, not shown to handlers). The queue and claim page show that reason as a status tooltip, and the claim page has a Retry claim button that starts a fresh worker. Provider reasoning included in an agent message is logged as a separate activity event when available.
- Failed claims can be retried in bulk from the queue with a bounded concurrent dispatch. Individual retry still starts only the selected claim's durable graph, and failed claim detail pages show the persisted, handler-appropriate failure description.
- A persisted circuit breaker (`circuit_breakers` table, `GET /api/breakers`) tracks consecutive retryable failures of the backend and the model provider. After 3 it opens, the dispatcher pauses the run and logs a `circuit_open` activity, and the current-run panel explains the pause in plain language. After a 60-second cooldown a resume lets exactly one probe claim through; success closes the breaker and failure reopens it. Each run also records the `configuration_version` in force when it started.
- Queue runs can be paused, resumed from each claim's saved LangGraph checkpoint, or cancelled from the current-run panel. Pausing preserves unfinished claims and checkpoints; cancellation marks unfinished run items as cancelled without deleting claim state.
- Available automatic work (`GET /api/claims/available`) includes waiting and sent-back claims, plus sent-back work whose lease is stale. Freshly leased claims are excluded. A run cannot be completed while it still has unprocessed (`to_do`) or in-progress claims, and `HarnessRepository`'s retry backoff and automatic-failure threshold take an injectable clock/config for deterministic tests.
- Active, decided and errored live claims can be reset individually from their detail page or globally from the queue with `POST /api/claims/{claim_id}/reset` and `POST /api/claims/reset` using `{"claim_ids": []}` for all eligible claims. Reset clears decisions, payments, events, harness records, usage, timing, recovery metadata and durable checkpoints, then returns claims to `waiting`; evaluation copies and already-waiting claims cannot be reset.
- `e2e/`: Playwright tests use the dashboard and an in-memory demo backend on ports 3100 and 8100. A test-only adapter accepts backend-owned work and uses the scripted model; fixtures exercise the lease-protected APIs. Cypress component tests live next to the components (`*.cy.tsx`).
- `e2e-durable/`: a second Playwright suite (`durable.spec.ts`, `npm run e2e:durable`, `playwright.durable.config.ts`) against the dashboard (port 3101), a durable backend (`backend/demo_durable_app.py`, port 8101) and the stand-in agent service (port 8003): an approved sign-off dispatches without blocking the request and pays within five seconds, and a rejected sign-off sends the claim back to waiting for sign-off rather than paying it.
- `README.md` documents the project with setup and run instructions for Windows and Mac

Durable state implementation now includes:

- `backend/payout.py` and `POST /api/payout` own the payout calculation used by
  the agent, including the sign-off flag.
- The database uses the Postgres/Supabase URL, creates the `undercover` schema,
  persists attempt/thread and sign-off
  metadata, and keeps repeat payments and identical decisions idempotent.
  Payments are also stored in a unique-per-claim `payments` table, alongside
  the LangGraph checkpoint tables in the Postgres schema. `backend/database.py`
  and `agent/graph.py`'s `PostgresSaver` checkpointer share one bounded
  connection pool per process (`backend/pg_pool.py`, capped at 4 connections),
  instead of each opening its own raw connection.
- `agent/graph.py` provides the synchronous LangGraph claim graph with an
  interrupt for handler sign-off, rejection feedback, and a separate payment
  node. `npm run dev` starts the AgentCore-compatible local app on port 8080.
- Langfuse tracing is optional and disabled when its keys are absent. The
  Playwright environment explicitly disables external database, tracing and
  agent-service access.
- The dashboard shows sign-off status and handler notes and can reject a
  proposed payout for re-review, and polls the claim after a sign-off action
  until it reaches a final state rather than assuming the immediate response
  is final.
- If dispatching a resume fails after a handler signs off or sends a decision
  back, the committed claim remains unchanged and a warning is logged. A
  sent-back claim is eligible for a later dispatch; a signed-off summary may
  need reconciliation if the resume never arrives.
- An opt-in PostgreSQL integration test
  (`backend/tests/test_postgres_integration.py`) seeds, checkpoints and reads
  back through a real schema when `POSTGRES_INTEGRATION_TEST_URL` is set to a
  disposable PostgreSQL instance, and is skipped otherwise. It is gated on
  its own variable, never the application's `DATABASE_URL`, so it can never
  run against a developer's real configured database by accident.

How to run it (Node 26 is required, see `.nvmrc`; run `uv sync` and `npm install` first, and put `OPENROUTER_API_KEY` in `.env` for the real agent):

- Local/development/production: set `DATABASE_URL` to a PostgreSQL/Supabase database, then use `npm run dev`, `npm run dev:development` or `npm start`. The backend and LangGraph checkpoint saver share the `undercover` schema.
- Local with the scripted agent and no API key: `npm run dev:demo` uses an isolated in-memory SQLite fixture for the demo only.
- Agent on the command line: `uv run -m agent.worker CLM-1001`, or `uv run -m agent.worker` for an initial snapshot of the eligible queue in backend-owned batches of up to 25. Use `--cap 5` (or another positive cap) for a bounded queue run; caps over 25 use successive batches. With handler authentication enabled, set `UNDERCOVER_HANDLER_ACCESS_TOKEN` to a signed-in handler's access token.
- Everything checked: `npm run check` (includes `npm run e2e:durable`)

Implementation notes: the payout is capped by the amount claimed, not by per-category plan limits (the agent works the plan limits out from the wording). PostgreSQL is the application runtime database; the `undercover` schema contains the application tables and LangGraph checkpoint tables. Graph checkpoints use `durability="sync"`. Sign-off commits the payment before dispatching the saved graph's continuation; a failed dispatch does not undo that payment. A missing `DATABASE_URL` fails application startup rather than creating a local database file.

Improvement state implementation now includes:

- `backend/configuration.py` seeds `MODEL_NAME` (when set to a free model) as
  the sole allowed model at default reasoning and zero price, instead of the
  lab's fixed allowed-model list.
- A handler can create an already-approved configuration or recipe version
  directly (`POST /api/configuration/versions`, `POST /api/recipes/versions`),
  not only through improver-proposed-and-approved changes; a disallowed model
  is still refused.
- `agent/improver.py`'s `read_results` tool returns the latest evaluation's
  misses, its five weakest correct explanations, and prior finished rounds'
  evidence (not just the current round), so the improver can read richer
  context than its own round. The improver's recipe-driven, free-form tool
  choice (including `conclude_round`) is unchanged by design: the recipe
  itself (`data/improver_recipe.md`) is a versioned, swappable, improvable
  artifact, not a fixed sequence to hard-code.
- `backend/improvement.py` snapshots the full recipe content (not just its
  version number) at round start, and the round's budget stop condition
  compares total round spend — evaluations, judge calls and improver cost
  together — against the configured budget, not improver cost alone.
- The improver and its evaluation runs carry round-scoped Langfuse trace/
  session metadata, so a round's work is traceable end to end.
- `dashboard/components/ImprovementView.tsx` shows a staged progress stepper
  for the current round (initial evaluations → change approval → final
  evaluations → recipe approval → verdict, or "stopped"), a before/after
  model-settings diff on a pending configuration proposal, and an expandable
  configuration/recipe diff per round in history
  (`ImprovementRoundHistory.tsx`).
- `e2e/improvement.spec.ts` covers a senior handler approving a configuration
  proposal (and the decision surviving a reload — the same fallback path
  used after a real restart), a senior handler rejecting a proposal with a
  reason, and concluding a round with no evaluations rolling back the
  version. The agent-service proposal routes remain unauthenticated by
  design, matching `docs/PLAN_IMPROVE.md`; a junior handler being denied
  these actions is covered at the Vitest component level rather than
  Playwright, since the e2e harness has no Auth stand-in yet to distinguish
  handler roles (deferred to a later build).

Brand notes: the brand file names Sea Green and Coral without hex values, so the dashboard uses `#2E9E83` and `#F4845F`.

## Copilot plan (in progress)

Phases 1-5 are implemented: handler-owned API conversations and durable
LangGraph turns, confirmation waits, isolated handler memory, and the
dashboard sidebar. Phase 6 adds a separate Copilot AgentCore Runtime beside
the claim-agent Runtime, local loopback transport on `127.0.0.1:8081`,
conversation-ID Runtime sessions, Identity lookup of only
`OPENROUTER_API_KEY` and `DATABASE_URL`, and separately scoped optional
handler-memory IAM. Handler memory uses its own S3 prefix, S3 Vectors index
and SageMaker endpoint; it does not use AgentCore Memory or customer memory.

Offline verification: the Python suite passed 621 tests with 86.51% total
coverage, the TypeScript/dashboard suite passed 127 tests, Cypress passed 10
component tests, standard Playwright passed 28 tests, durable Playwright
passed 2 tests, static Playwright passed 7 tests, and Copilot-specific
light/dark and sign-off refresh browser coverage passed. The Copilot loopback
ping and health operation also responded locally. The staged package smoke
test imports and checks the exact Copilot Runtime entrypoint using the locked
`runtime` dependency group.

The latest `npm run check` run passed Python validation (613 tests passed,
18 skipped, 85.93% coverage), TypeScript/dashboard validation (127 tests), and
the server and context checks. In the AgentCore Runtime checks, the package
smoke test and synthesized-policy checks passed, but the static-policy test
failed because the pre-existing, user-modified `runtime/policy.json` contains
broad Gateway/customer-memory statements. The deployment stack filters that
file from synthesized runtime attachments, but the static-policy check remains
red. The file was preserved and not weakened. Because the command stops on
failure, Cypress and end-to-end checks did not run in this invocation.

No AWS resources were created, changed or deployed, and no live Runtime,
Gateway, Supabase or S3 memory check or Dana handover was run. The deployment
notebook's source cells were read without execution; its use of AgentCore
Memory and a shared third API-key credential conflicts with `docs/COPILOT.md`,
so the implementation follows the brief's separate S3-based handler memory
and two-credential rule. Backend tests verify sign-off payment exactly once
and cancellation without payment; an offline Playwright stand-in verifies the
claim page refreshes to show a confirmed payment after the Copilot turn ends.
Live payment integration and automated accessibility checks remain
unverified. Copilot changes are committed separately; unrelated worktree
changes were left untouched.

Copilot also supports optional Langfuse tracing when both Langfuse keys are
configured. It records operational model/tool metadata and usage without
private conversation, tool, customer, claim or credential data; tracing
failures do not interrupt turns. The tracing and graph tests pass, and the
full Python suite passed 607 tests with 18 skipped at 85.89% total coverage.

Copilot operational logs now correlate dashboard requests, backend JWT
rejections, turn lifecycle, app API calls and model-provider calls with opaque
IDs. They record only safe statuses, durations, exception classes, JWT failure
categories and provider request IDs; tokens, request/response content and raw
error bodies are excluded. Dashboard polling uses a per-request ID, while the
background worker propagates the stable turn trace ID. The latest full Python
suite passed 613 tests with 18 skipped at 85.93% total coverage; all formatting,
lint and type checks passed. The TypeScript/dashboard suite passed 127 tests.
The claim-agent initial configuration now defaults to OpenRouter
`deepseek/deepseek-v4.1-flash` with low reasoning effort, matching the direct
claim graph default. The Copilot uses the same model with medium reasoning
effort. `MODEL_NAME` remains the shared model override; existing versioned
claim-agent configurations are preserved and can be changed in
`/configuration`.
