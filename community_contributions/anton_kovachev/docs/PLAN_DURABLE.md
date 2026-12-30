# Plan: durable state, approvals and hosted records

Source: `docs/DURABLE.md`, built to `docs/SPEC.md`, `docs/TECH_STACK.md`,
`docs/CODE_STANDARDS.md`, `docs/PROCESS.md`, `docs/BRAND.md`,
`docs/STATUS.md` and the existing pilot implementation. The implementation
tracks this plan; unchecked criteria are intentionally still pending live or
integration validation.

> **Lab sidenote:** For consistency with the course, read
> `labs/week2day3.ipynb` and build the solution in the same style as the lab.
> Where the lab and this brief differ, follow the brief.

## What we are building

The pilot becomes a restart-safe claims system:

- The payout rules from `labs/week2day1_payout.py` become a backend operation
  and an agent tool. The backend remains the source of truth for the
  approval-limit rule.
- Every claim run is traced in one Langfuse session, including work before and
  after a handler sign-off.
- The backend uses PostgreSQL/Supabase from `DATABASE_URL` at runtime.
  Isolated SQLite fixtures remain only for offline tests and the demo app.
  SQL remains portable where the test double needs it.
- The claim agent becomes a hand-written synchronous LangGraph graph with a
  Postgres checkpointer and `durability="sync"`. The queue coordinator remains
  on `create_agent`.
- An over-limit approval interrupts the graph. The dashboard records a
  handler's approval or rejection, then the backend calls the separate agent
  service after the sign-off has been saved.
- A stopped claim resumes from its saved thread with the same attempt. An
  errored claim starts a fresh attempt. Decisions and payments are
  idempotent, while conflicting decisions remain errors.
- The dashboard shows the changed states, sign-off details and payment result
  without adding sign-in, customer messaging or real payments.

The existing pilot API contract remains: every operation has an
`operation_id`, a one-line docstring and no optional inputs. The existing
`data/evals/` boundary remains unchanged.

## Decisions and boundaries

- **Persistence boundary:** the application database and LangGraph checkpointer
  use PostgreSQL/Supabase in the `undercover` schema. Isolated SQLite is a
  test/demo-only implementation and is never selected by normal application
  startup.
- **Connection budget:** configure no more than four application/checkpointer
  connections per process. Verify the complete local stack stays below the
  Supabase free-plan budget of twelve active `postgres` connections.
- **Thread identity:** use one stable LangGraph thread id per claim attempt
  that can be recovered from persisted claim state. Resuming a stopped or
  signed-off claim must not create a new attempt or thread.
- **Attempt identity:** increment attempts only for a genuinely fresh run,
  including a retry after an error. Re-entry after interruption, sign-off or
  an ambiguous process exit resumes the existing attempt.
- **Payment boundary:** the graph's `pay` node is the only route to payment.
  The backend payment operation remains idempotent and enforces the limit even
  if a caller bypasses the graph.
- **Sign-off semantics:** save an approved or rejected sign-off before
  contacting the agent service. Approval resumes at payment. Rejection sends
  the handler's note back through the graph so the agent reviews the claim,
  recalculates the payout and can request another sign-off.
- **Tracing:** create one Langfuse trace/session identity from the claim id and
  thread id, and propagate it through graph nodes and resumed invocations.
  Tests use a stub/no-op client and never require Langfuse credentials.
- **Environment behavior:** `npm run check` moves `.env` away or otherwise
  runs with no Supabase, Langfuse or OpenRouter credentials. Real model work is
  manual, reseeded first and capped at five claims.

## Phase 1: payout operation and tracing foundations

Bring the payout experiment into the product before changing the agent
runtime. This gives later graph nodes a typed, testable calculation and makes
the first new observability contract stable.

Todo:

1. Extract the reusable payout models and calculation from
   `labs/week2day1_payout.py` into the product's backend/domain code, keeping
   the rules, rounding, deductibles, benefit maximums, add-ons and
   `needs_sign_off` result intact.
2. Add a backend payout operation that takes a policy id, benefit, payout
   lines and any amount paid by others, and returns the calculation, payout
   and sign-off requirement. Validate unknown policies/benefits, invalid
   quantities, negative values, non-finite numbers and amounts with more than
   two decimal places using the repository's normal 422/404 errors.
3. Add the corresponding typed agent tool and remove payout arithmetic from
   prompts or duplicated agent-only rules. Keep `submit_decision` responsible
   for recording the decision, not for inventing a payout.
4. Add Langfuse integration behind a small tracing boundary. Start one
   claim-scoped trace/session using the claim and thread identifiers, record
   model calls, tool calls/results, graph-node transitions, interruptions,
   handler answers and payment outcomes, and flush safely at run completion.
5. Add a no-op/stub tracer for unit and integration tests. Do not let missing
   Langfuse credentials prevent local tests or the demo app from starting.
6. Document the new payout operation and trace configuration in the relevant
   module docstrings/configuration without exposing secrets.

Success criteria:

- [x] Unit tests reproduce the payout lab's normal and edge cases, including
  deductibles, per-item limits, cash, paid-by-others, benefit maximums and a
  payout exactly at and just above $1,000.
- [x] The backend payout operation returns the same calculation as the
  extracted rule for representative policies and rejects invalid input with
  the expected API status.
- [ ] A stub-model claim run records a trace/session id and includes at least
  one model call, payout-tool call/result and decision event without network
  access or Langfuse credentials.
- [x] `uv run pytest` passes with coverage at least 80% for the changed
  Python modules.
- [ ] With `.env` moved out of the way, importing and starting the test app
  does not attempt a Supabase, Langfuse or OpenRouter connection.

## Phase 2: portable persistence and Supabase seeding

Replace the single SQLite connection with portable SQLAlchemy Core storage and
make both the application tables and LangGraph checkpointer live in the
`undercover` namespace on Postgres.

Todo:

1. Define the SQLAlchemy Core metadata and tables for claims, events,
   references, harness runs/todos/activity, claim attempts/checkpoint
   metadata, sign-offs and payments. Add the fields needed to distinguish
   current status, attempt/thread id, interruption reason, sign-off decision,
   rejection note, payment actor and payment time.
2. Preserve the existing repository interfaces where practical, but replace
   SQLite-specific SQL (`INSERT OR IGNORE`, `?` placeholders, `lastrowid`,
   `sqlite3.Row`) with SQLAlchemy expressions and typed row conversion.
3. Configure SQLite engine creation for tests/local fallback and Postgres
   engine creation from `DATABASE_URL`. Set the Postgres search path to
   `undercover`, create the schema and use bounded pools of at most four
   connections per process.
4. Make startup migrations/schema creation idempotent. Ensure the LangGraph
   Postgres checkpointer tables are created in the same schema and are not
   mixed with application tables.
5. Update seed loading so all current `data/` records can be reseeded on
   either backend without duplication, while never reading `data/evals/` or
   `data/security/`.
6. Add a controlled reset/reseed command for development and live validation.
   It must be explicit, safe for tests, and documented; it must not run during
   ordinary app startup.
7. Keep in-memory SQLite fixtures for fast unit/integration tests and add a
   Postgres integration fixture that is opt-in and skipped when no test
   database URL is available.

Success criteria:

- [x] With no `DATABASE_URL`, the full Python test suite uses SQLite and no
  network connection.
- [ ] With a test Supabase `DATABASE_URL`, schema creation and seeding
  complete idempotently; reseeding leaves one copy of each of the 25 claims
  and reference records.
- [ ] Application tables and checkpointer tables are visible under the
  `undercover` schema, and ordinary repository queries work without
  backend-specific SQL branches.
- [ ] A concurrent test of the configured pool does not exceed four
  application/checkpointer connections per process.
- [x] Existing read API responses remain compatible, including claim events,
  statuses, decisions, payments and handler data.
- [x] `uv run pytest` and `pyright` pass with at least 80% coverage.

## Phase 3: durable claim graph and approval loop

Replace the current per-run `create_agent`/`InMemorySaver` claim worker with
the hand-written LangGraph graph from the lab, adapted to the product API and
durable state requirements.

Todo:

1. Define a typed `ClaimState` containing messages, claim id, attempt/thread
   metadata, decision, payout/calculation, rationale, approval state,
   rejection note and the information needed to continue after a restart.
2. Implement focused graph nodes for loading instructions/context, calling
   the model with the read and payout tools, recording a structured decision,
   requesting approval with `interrupt()`, handling the handler answer,
   re-reviewing after rejection and paying the approved amount.
3. Keep the current safeguards as graph nodes/wrappers: record every step,
   return backend refusals to the model, retry transient tool calls and stop
   after at most 30 model calls. The graph itself must never bypass the
   backend's payout-limit check.
4. Remove `pay_claim` from the claim agent's tool list. Paying is a graph
   step: immediately after an at-limit approval, or after a successful
   sign-off for an over-limit approval.
5. Compile the graph with the synchronous Postgres checkpointer and invoke it
   with `durability="sync"`. Use a stable configurable thread id and inspect
   persisted state before deciding whether to start fresh or resume.
6. Record a claim's status transitions consistently: `in_progress` while
   actively running, `waiting_for_sign_off` while interrupted, `decided` after
   decline/referral/payment, and `error` after a provider/runtime failure.
7. On rejection, append the handler's note as model-visible state, return to
   review/calculation, and allow repeated approval requests until the claim is
   successfully approved or fails. Keep the original sign-off history.
8. Ensure code before `interrupt()` is safe to execute again, because LangGraph
   reruns the interrupted node from its beginning on resume. Put side effects
   such as payment in their own idempotent node.
9. Keep the queue coordinator on `create_agent`, but teach it to find and
   resume interrupted/stopped claim threads before starting fresh claims.

Success criteria:

- [x] A stub-model approval at or below $1,000 runs through decision and
  payment exactly once and ends `decided`.
- [x] A stub-model approval over $1,000 records the decision, enters
  `waiting_for_sign_off`, persists the interrupt payload and makes no payment.
- [x] Resuming with an approved handler answer pays once, records the handler
  and timestamp, shows `in_progress` during the handoff, then ends `decided`.
- [ ] Resuming with a rejected answer records the note, sends it back to the
  model, recalculates the payout and can interrupt again for a new sign-off.
- [x] A backend call attempting an over-limit payment without a saved sign-off
  still returns 409, regardless of graph state or caller.
- [x] Replaying a decision or payment already recorded returns the existing
  claim/payment as done; a different decision on a decided claim is rejected.
- [ ] A claim stopped after an intermediate node resumes with the same thread
  and attempt, produces one decision and does not duplicate payment.
- [ ] A provider/runtime error stores the failure reason and leaves the claim
  eligible for a fresh attempt on the next run.
- [ ] Stub-model tests cover approval, decline, referral, rejection/re-review,
  interruption, restart, retry, duplicate decision and duplicate payment.

## Phase 4: agent service and backend handoff

Make the claim graph callable as its own small web service, while retaining
the command-line worker and keeping sign-off durable even if the service is
temporarily unavailable.

Todo:

1. Add the agent service entry point with a typed operation to start or resume
   one claim thread. It must use `UNDERCOVER_AGENT` defaults consistently and
   share the configured backend, checkpointer and Langfuse setup.
2. Add the backend client for the service and a setting for
   `UNDERCOVER_AGENT`, defaulting to `http://127.0.0.1:8002`.
3. Change `npm run dev` and the Windows-compatible production/development
   scripts to start backend, dashboard and agent service together. Keep the
   service independently startable for tests and cloud deployment.
4. Change sign-off handling so it validates and saves the handler response
   transactionally, then dispatches the agent service without holding the
   request open for payment. A failed dispatch must be visible in an event or
   retryable status, but must not roll back the saved sign-off.
5. Make the service's next queue/run invocation discover claims that are
   interrupted or signed off while it was away and resume them before fresh
   work.
6. Add a stand-in service on port 8003 for end-to-end tests. It should record
   the received claim/thread/sign-off payload and invoke a stub graph or
   return a deterministic response without a model.
7. Add explicit health/readiness behavior for the service and surface service
   errors in the backend/dashboard using existing error conventions.

Success criteria:

- [ ] A local start command brings up backend, dashboard and agent service on
  their documented ports on Windows and macOS/Linux.
- [ ] A saved dashboard sign-off reaches the stand-in service on port 8003,
  and the e2e test proves the backend does not wait for payment before
  returning the sign-off response.
- [ ] If the agent service is stopped, the sign-off remains stored and the
  next agent run resumes and pays the claim.
- [ ] Replaying the same service request does not create a second decision,
  attempt or payment.
- [ ] Service and backend health checks return typed, useful responses, and
  no secret or database URL appears in logs.

## Phase 5: durable queue, dashboard and API behavior

Expose the new persisted state to handlers and make queue runs restartable
without changing the pilot's core user experience.

Todo:

1. Update claim and queue models/API responses with attempt count, thread/run
   state, interruption/sign-off details, rejection note, payment actor/time
   and any dispatch/error status needed by the dashboard.
2. Preserve operation ids, one-line docstrings and required-only inputs while
   adding any resume, sign-off rejection or agent-service operations.
3. Update the claim page to show the waiting-for-sign-off payload, handler
   decision, rejection note, payment amount, approver and timestamp. Keep
   sign-off and payment distinct in the data model even if the UI uses one
   concise action flow.
4. Show `in_progress` between a saved sign-off and the resumed payment, and
   poll until the graph reports a final state. Make retry behavior explicit
   for errors.
5. Update queue controls and CLI behavior so a stopped queue is completed by
   the next run, resumed claims are prioritized, and the claim cap counts
   claims worked rather than duplicate resumes.
6. Add typed dashboard API/client changes and component tests for all new
   states, including dark mode and the existing brand/money formatting.
7. Add integration tests for concurrent sign-off/payment/resume requests and
   verify transaction boundaries prevent duplicate payment.

Success criteria:

- [ ] Playwright shows an over-limit claim waiting for sign-off with the
  calculated payout and no payment.
- [ ] Approving it in the dashboard shows `in_progress`, reaches the stand-in
  agent service, and shows paid with handler and time within five seconds.
- [ ] Rejecting a sign-off shows the note and a subsequent agent pass requests
  a corrected sign-off rather than paying.
- [ ] Restarting the backend/agent and rerunning the queue resumes the stopped
  claim with unchanged attempt count and completes all capped claims.
- [ ] A failed claim returns to the queue and the next run starts a new
  attempt, while an interrupted claim does not.
- [ ] The dashboard and API show one decision and one payment after repeated
  callbacks or refreshes.
- [ ] Focused frontend tests, component tests and the end-to-end suite pass.

## Phase 6: hardening, live validation and documentation

Prove the local/test behavior, then perform the limited real-service checks
required by the brief and update the product documents.

Todo:

1. Add/adjust tests so `npm run check` runs with `.env` unavailable and no
   external service credentials. Use stubs for models, Langfuse and the agent
   service.
2. Add a Postgres/Supabase integration test profile that is opt-in and
   documents the required `DATABASE_URL`; never make the normal check depend
   on it.
3. Reseed Supabase before any real-model run, cap it at five claims, and
   verify one over-limit claim through the dashboard using the Playwright MCP
   server.
4. Inspect Supabase connection activity during the live run and verify no
   more than twelve active `postgres` connections, with each process configured
   for at most four.
5. Query Langfuse for the held claim and verify one session has traces both
   before and after the sign-off.
6. Run the full required checks and fix failures without lowering thresholds,
   disabling rules, skipping tests or using `--no-verify`.
7. Update `docs/SPEC.md`'s queue-working description to match durable resume
   and sign-off behavior without changing its Rules section.
8. Update `docs/TECH_STACK.md`, `docs/PROCESS.md` and `docs/STATUS.md` with
   SQLAlchemy/Supabase selection, graph/checkpointer architecture, agent
   service ports, environment variables, test commands and recovery behavior.
9. Update `README.md` with local SQLite and Supabase setup, Windows and
   macOS/Linux commands, reseeding, optional Langfuse configuration, service
   ports, queue resume, sign-off rejection, and the five-claim live-run rule.

Success criteria:

- [ ] `npm run check` passes with `.env` moved out of the way, including
  Python/TypeScript formatting, lint, type checks, unit coverage thresholds,
  component tests and Playwright e2e tests.
- [ ] The e2e suite uses the stand-in agent on port 8003 and never calls a
  model, Supabase or Langfuse.
- [ ] After a fresh Supabase reseed, a default-model run capped at five claims
  completes five claims and leaves any over-limit approval waiting.
- [ ] A Playwright sign-off on the live held claim results in one payment with
  handler and timestamp within five seconds.
- [ ] Supabase activity confirms no more than twelve active `postgres`
  connections during the live run.
- [ ] Langfuse shows the held claim's pre-sign-off and post-sign-off work in
  the same claim/thread session.
- [ ] The four named product documents and `README.md` describe the shipped
  behavior and commands accurately.
- [ ] Work is checked phase by phase and committed through the pre-commit
  hook, with no push.

## Phase 7: PostgreSQL-only application persistence

Remove SQLite as an application runtime backend. The UnderCover application
and the LangGraph checkpointer must use the same PostgreSQL `undercover`
schema, while retaining the existing application tables and adding any
records currently supplied only by the SQLite schema.

Todo:

1. Make `DATABASE_URL` mandatory for backend, agent service and worker
   processes outside explicitly isolated test fixtures; remove local,
   development and production SQLite fallbacks from runtime settings and
   startup paths.
2. Consolidate the PostgreSQL DDL for claims, reference data, events,
   payments, harness records, claim attempts and checkpoint metadata under
   the `undercover` schema, adding foreign keys, indexes and uniqueness
   constraints required by the existing application behavior.
3. Replace SQLite-specific execution and migration branches with PostgreSQL
   transactions and typed row conversion, preserving the existing repository
   and API contracts.
4. Make startup schema creation and reseeding idempotent on PostgreSQL, with
   an explicit reset/reseed command and no destructive work during ordinary
   startup.
5. Configure the application and `PostgresSaver` to use the same bounded
   connection policy and schema/search path, and fail clearly when the
   database configuration is missing or invalid.
6. Keep unit tests deterministic without external services by using isolated
   test doubles or an opt-in PostgreSQL test database; add a required
   PostgreSQL integration profile for schema, seed, repository and checkpoint
   verification.

Success criteria:

- [x] Starting the backend or durable agent service without `DATABASE_URL` fails
  with a clear configuration error and never creates an SQLite database.
- [ ] A configured PostgreSQL database contains one `undercover` schema with
  all application tables and LangGraph checkpoint tables.
- [ ] Reseeding is idempotent and leaves exactly one copy of each seeded claim
  and reference record, including events, payments and harness records.
- [ ] Existing API, sign-off, payment, harness and dashboard behavior remains
  compatible on PostgreSQL.
- [ ] The normal test suite remains offline and deterministic; the opt-in
  PostgreSQL integration suite passes when `TEST_DATABASE_URL` is configured.
- [x] No application startup path selects SQLite by default, uses SQLite-specific
  runtime SQL, or creates
  `undercover*.db` files.

## Phase 8: crash recovery and durable queue resumption

Guarantee that a claim process can be restarted after a crash and continue
from the latest synchronously persisted LangGraph checkpoint without
duplicating decisions, events or payments.

Todo:

1. Persist the claim attempt and stable thread id before the first graph
   invocation, and define the recovery states for queued, running,
   interrupted, signed-off, completed and failed claims.
2. Invoke every durable graph run with synchronous checkpoint durability and
   inspect the PostgreSQL checkpoint state before choosing fresh execution or
   resume execution.
3. Make every graph node before an interrupt replay-safe, isolate payment and
   other side effects behind idempotent PostgreSQL operations, and ensure a
   crash between nodes leaves a recoverable claim rather than a false
   completion.
4. Update queue discovery and the agent service so the next process start
   prioritizes interrupted/running claims with saved threads, resumes saved
   sign-offs, and starts a new attempt only for explicitly failed claims.
5. Add fault-injection tests that terminate execution after each meaningful
   node/checkpoint, restart the worker, and verify continuation from the
   persisted checkpoint with one decision and one payment.
6. Add recovery observability: record restart/resume events, preserve the
   original attempt count and thread id, and expose the last checkpoint or
   recovery status through the existing API/dashboard models.

Success criteria:

- [ ] Rebuilding the durable graph after a persisted interrupt resumes the same
  PostgreSQL thread and attempt from the saved checkpoint.
- [ ] Killing a claim worker after an intermediate node and restarting it
  resumes the same PostgreSQL thread and attempt from the last checkpoint.
- [ ] Killing the process while waiting for sign-off preserves the interrupt;
  a later handler response resumes payment without rerunning prior work.
- [ ] Replaying or concurrently resuming a claim produces one decision, one
  payment and no duplicate side effects.
- [ ] A failed claim records its failure and starts a fresh attempt only when
  explicitly retried; an interrupted claim never increments its attempt.
- [ ] Queue and service recovery tests pass with injected crashes at every
  graph boundary.
- [ ] `npm run check` passes, and the recovery behavior is documented in
  `docs/STATUS.md`, `docs/TECH_STACK.md` and `README.md`.

## Out of scope

Sign-in, customer messages, real payment processing, rejection workflows
beyond the specified handler sign-off/review loop, future swarm, improvement,
security, context, runtime and copilot features, and any access to
`data/evals/` or `data/security/`.
