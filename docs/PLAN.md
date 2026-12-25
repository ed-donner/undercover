# Pilot implementation plan

## Goal and scope

Build the claims pilot in `docs/SPEC.md` from the existing hello-world skeleton: a FastAPI/SQLite backend, a React dashboard for handlers, and a LangChain agent on OpenRouter. The backend owns records, workflow state, instructions and simulated payments. The agent reaches these only through the backend API.

The pilot uses the 25 claims in `data/claims.json`. Import only the explicitly named business files needed below; never scan all of `data/`. Do not open or serve `data/evals/`, the held-out claims, the claims manual or the separate security fixture. Customer claim history is available, but the agent's decision instructions use the policy wording alone, without adding manual-only rules.

Keep the existing quality checks and 80% Python and TypeScript coverage thresholds. All automated tests use a stub model and isolated test databases; they require no OpenRouter key and make no model calls. No sign-in, real payments, customer messages, evaluations, cloud resources or later-day features are included.

The explicit CLI retry and local claim reset extensions at the end of this document are implemented. The [dashboard-trigger addendum](PLAN_DASHBOARD_TRIGGER.md) was also implemented and verified on December 25, 2026; it supersedes this baseline's CLI-only trigger restriction. Completed phases and dated verification below retain the history of the baseline and its extensions. See [current status](STATUS.md) for delivered operation.

## Workflow and API approach

These rules describe the delivered phases 1–6. The planned retry extension below adds a controlled exception for a failed in-progress claim.

- Queue states: `waiting`, `in_progress`, `waiting_for_sign_off`, `decided`. Map seed status `open` to `waiting`, retaining the original queue order.
- Store the decision (`approve`, `decline`, `refer`) separately from queue state and payment state. An approval over $1,000 remains an approval while it waits for sign-off. A referral is a completed agent decision for a handler to consider.
- An approved payout of $1,000 or less can be paid immediately. A larger approval must wait for an eligible handler's sign-off. Payment is a separate backend operation with a required amount, and succeeds only for the approved amount. Use integer cents internally and explicit USD amounts in API responses and the UI.
- Sign-off records a handler and the specific approved decision and amount. The agent has no sign-off tool. With no sign-in in this pilot, selecting a handler is an operational record, not authenticated identity.
- Store ordered, timestamped activity events with claim and thread IDs: run started, tool action, tool result summary, decision, payment, sign-off and run failure. Show concise operational activity without storing or displaying private model reasoning.
- Use simple polling for queue, detail and activity updates. The baseline runs the agent from the command line; the delivered dashboard-trigger addendum adds a per-claim run button using the same execution workflow.
- Give every API operation a stable `operation_id`, a one-line docstring, typed request/response models and no optional inputs. Operations without inputs remain input-free. Use explicit error responses for missing records, invalid input and workflow conflicts.

The endpoint names below are the intended contract. Keep tests, agent tools and dashboard aligned with it during implementation.

## Phase 1 — Persist the business records

Build a small SQLite persistence layer and seed it from the company settings, plans, policies, customers, handlers, queue and policy wording. Store agent instructions in the backend. Preserve source text and document contents so the handler and agent can inspect the same evidence. Establish storage before exposing mutations so workflow rules have one source of truth.

Success criteria:

- [x] A fresh temporary database imports exactly 25 waiting claims in source order, three plans and three handlers, with valid policy/customer links and complete items and supporting documents.
- [x] Initialization is repeatable: running it twice does not duplicate records or overwrite existing decisions, payments or activity. Closing and reopening SQLite retains updates.
- [x] Money round-trips exactly in cents, including values such as $1,000.01; negative and non-finite payout inputs are rejected.
- [x] Tests verify the seed loader reads only its named allowlist of files. No evaluation records, claims-manual text or security fixtures enter storage or agent context.
- [x] Backend-owned instructions direct the agent to read the claim, policy, customer history and wording, apply limits/add-ons/refunds/deductibles, and return a decision with calculation, a two- or three-sentence explanation and relevant policy sections.
- [x] `npm run check:python` passes with the persistence tests and at least 80% coverage.

## Phase 2 — Expose the claim workflow and enforce payment controls

Add read operations for the queue, claim details, policy, customer history, plans, wording, instructions, handlers and activity. Add explicit start, decision, sign-off and payment operations. Enforce the approval limit in the backend transaction so a direct API call cannot bypass it.

Intended operations: `GET /api/claims`, `GET /api/claims/{claim_id}`, `GET /api/policies/{policy_id}`, `GET /api/customers/{customer_id}`, `GET /api/plans`, `GET /api/policy-wording`, `GET /api/instructions`, `GET /api/handlers`, `GET /api/claims/{claim_id}/activity`, and `POST` operations under the claim for `start`, `decision`, `sign-off` and `payment`. Start takes a thread ID; decision takes the thread ID, outcome, payout, calculation, explanation and policy references; sign-off takes a handler ID; payment takes an amount. Provide a narrow activity-write operation for the agent's tool and failure events, with all fields required.

Success criteria:

- [x] `GET /api/health` still returns HTTP 200 with `{"status":"ok"}`; `GET /api/claims` returns 25 claims in source order, initially `waiting`.
- [x] Detail and related-record calls return the full story, itemized amounts, document text, policy/trip/add-ons, customer history and policy wording. Unknown IDs return 404.
- [x] OpenAPI tests verify unique operation IDs, one-line route docstrings and required inputs for every operation; no endpoint exposes arbitrary filesystem paths or evaluation data.
- [x] API tests show waiting → in progress → decided for decline, refer and approvals up to $1,000; an approval over $1,000 moves to waiting for sign-off with no payment recorded.
- [x] Payment tests cover $999.99, $1,000.00 and $1,000.01. The first two approved amounts can be paid; the third returns a workflow conflict until valid sign-off, with no balance or payment change on failure.
- [x] Unknown or ineligible handlers cannot sign off. An eligible handler's sign-off records the handler, time, decision and amount; the claim becomes decided and the separate payment operation can then succeed.
- [x] Tests reject payment before approval, payment on declined/referred claims, mismatched amounts and duplicate payment. Duplicate starts or decisions cannot replace an existing run, decision or sign-off, and competing payment requests cannot create two payments.
- [x] Activity is persisted in order for each transition, and failed mutations leave state unchanged. `npm run check:python` passes.

## Phase 3 — Make the agent work one claim and the waiting queue

Replace the hello-world agent with API-backed tools and backend-loaded instructions, using LangChain `create_agent`. Keep `run(claim_id, thread_id)` as the entry point, with injectable stub-model support for tests. Use the existing default `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME` when set. Expose read, decision, payment and activity tools; keep handler sign-off outside the tool set.

Add `agent/__main__.py` so `uv run -m agent CLM-1001` works one waiting claim, and `uv run -m agent` fetches and works every waiting claim sequentially in queue order. Each claim receives its own thread ID. Stream operational tool events back to the backend so handlers can follow progress while the process runs.

Success criteria:

- [x] Stub-model integration tests exercise reading all required evidence, saving approve/decline/refer outcomes, calculations, two- or three-sentence reasons and valid policy-section references through the API.
- [x] Tests demonstrate correct representative calculations from the wording: benefit and per-item caps, add-ons, other-party reimbursement and a deductible applied once. Expected results come from explicit test fixtures, without reading the answer key.
- [x] A stub run for an approval over $1,000 leaves an unpaid approval waiting for sign-off, including when the stub tries to invoke payment. The run cannot invoke a sign-off tool.
- [x] Tests verify instructions are fetched from the API, tools use HTTP rather than local data/database reads, and no test invokes a real model. Model configuration tests cover the default and `MODEL_NAME` override without network access.
- [x] CLI tests invoke both command forms with a stub: the single-claim command reports its decision; queue mode processes only waiting claims in source order with distinct thread IDs, skipping claims already started or completed.
- [x] Tool failures and interrupted runs leave visible failure activity and no fabricated decision or payment. Queue mode reports failures, continues to other waiting claims and exits nonzero if any run fails. A failed in-progress claim is visibly left for investigation rather than silently retried or paid.
- [x] `npm run check:python` passes, including CLI and API-backed agent integration tests.

## Phase 4 — Build the handler's queue and claim screens

Replace the health page with the claims workspace. Show queue state, customer, claim type, amount and decision where available; open a claim to inspect all evidence, policy and history, decision, payout calculation, policy references and payment/sign-off status. Add read-only instructions and an activity view. Use polling to show changes from the CLI without refreshing the page.

Apply the fonts, colors, rounded surfaces, US spelling and USD formatting in `docs/BRAND.md`. Use readable contrast, accessible controls and layouts that work on desktop and narrow screens. Start with the light theme; a theme switch is outside the pilot.

Success criteria:

- [x] Component tests cover queue loading, empty and error states; all four queue states; claim selection; full document text; customer history; and approve, decline and refer displays.
- [x] Component tests verify the decision explanation, calculation, relevant policy text, payment status, ordered activity and read-only instructions are visible, with accessible labels and no editing controls for instructions.
- [x] Polling tests show an in-progress claim receiving activity and moving to a completed decision without a page reload, and confirm polling stops on unmount.
- [x] With `npm run dev`, use the Playwright MCP server to inspect the queue, a claim detail, activity and instructions at desktop and mobile widths; check keyboard navigation, legibility, USD formatting and absence of horizontal overflow or browser console errors.
- [x] `npm run check:ts` passes with at least 80% coverage and no TypeScript `any`.

## Phase 5 — Complete handler sign-off and test the full journey

Add sign-off controls for claims waiting for approval, using the backend's eligible handlers. After successful sign-off, call the separate simulated payment operation and display the result. Disable pending actions and show API failures clearly. If payment fails after sign-off, retain the recorded sign-off and allow a safe payment retry without signing again.

Use isolated SQLite databases and stub-agent fixtures for end-to-end tests so they never alter the local working queue or spend API credits.

Success criteria:

- [x] Playwright tests cover queue → claim → completed decision, instructions, and activity arriving while a stub agent works a claim against the real backend.
- [x] A $1,000.01 approved fixture appears as waiting for sign-off and unpaid. A direct payment API request fails before sign-off; selecting an eligible handler, signing off and paying shows the recorded handler and exactly one successful payment.
- [x] End-to-end tests cover a $1,000 approval paid without sign-off, a decline and a referral without payment controls, failed sign-off, and a payment failure followed by a successful retry.
- [x] Use the Playwright MCP server to verify the sign-off flow, pending/error feedback and final payment state in the browser. Confirm activity and queue changes appear without manual refresh.
- [x] `npm run check` passes all Python, TypeScript and Playwright checks without weakening rules or coverage thresholds.

## Phase 6 — Verify the pilot and document the handover

Finish by checking the complete local workflow and documenting how to install, run, test and operate it. Keep the README short; put operational details in `docs/STATUS.md`.

Success criteria:

- [x] `uv sync` and root `npm install` install the project and checks. `npm run dev` starts both services; `/api/health` returns `{"status":"ok"}` and the dashboard loads the seeded queue.
- [x] `docs/STATUS.md` documents `.env` configuration with `OPENROUTER_API_KEY` and optional `MODEL_NAME`, local URLs, SQLite location and safe local reset instructions, sign-off/payment behavior and failed-run handling.
- [x] Status includes both `uv run -m agent` and `uv run -m agent CLM-1001`, explaining queue order, waiting-only processing, thread IDs and the requirement to run the backend first. Scripts and instructions work on Windows and macOS without shell-specific syntax.
- [x] An isolated stub-driven smoke run proves the documented CLI paths produce persisted decisions and activity visible in the dashboard. Automated checks remain independent of model credentials; live model accuracy is not claimed from stub tests.
- [x] Final `npm run check` passes with all thresholds intact. Review the diff for secrets, unrelated changes, evaluation access and accidental inclusion of out-of-scope features.
- [x] All completed criteria are checked and `docs/STATUS.md` reflects the delivered pilot. Each implementation phase has been committed after verification with the pre-commit hook enabled; nothing is pushed.

## Execution and review

This document is the planning deliverable only. Implementation begins when requested. Build phases in order; add tests, verify every criterion, check off completed items, update status and commit each phase as required by `docs/PROCESS.md`. Run `npm run check` after the final phase and report its result along with any remaining limitations.


## Implementation verification — December 24, 2026

The original six-phase pilot is complete. `uv sync`, root `npm install` and `npm run dev` were verified. Final `npm run check` passed: 39 Python tests (99.24% coverage), 11 TypeScript component tests (98.98% statement coverage) and six Playwright journeys, including both CLI entry paths through isolated stub-driven runs. Playwright MCP inspection covered desktop/mobile evidence, instructions, activity, keyboard focus, sign-off pending/error feedback and payment-only retry. The working database remains at 25 waiting claims with no activity.

All six implementation phases were committed with hooks enabled. No changes were pushed. At this baseline handover, the dashboard-trigger addendum was not implemented; its subsequent delivery is recorded in its own plan. Tests make no live model calls and do not establish live model decision accuracy. See `docs/STATUS.md` for operation and limitations.


## CLI retry extension — Explicit retry of a failed claim

Status: phases 7–10 are implemented and verified. The original phases 1–6 above remain delivered. This extension replaces the blanket exclusion of retries with an explicit, single-claim CLI retry. It added no dashboard trigger or background dispatcher; those were subsequently delivered under the separate addendum.

### User workflow and scope

A claim can remain `in_progress` after the agent fails before recording a decision. A handler inspects its activity, addresses the cause when possible, then explicitly requests another attempt:

```text
uv run -m agent CLM-1001 --retry
```

The command retrieves the current claim and its activity through the API. The backend accepts a retry only when the current thread has a persisted `run_failure` and the claim has no decision, sign-off or payment. It atomically replaces the failed thread with a fresh thread and records the retry, while retaining every earlier activity event. The CLI then reruns evidence collection and decision processing from the beginning through the existing API-backed agent tools.

A retry starts a new attempt; it does not resume model execution or reuse partial model context. The claim stays `in_progress` during the retry and follows the original decision, payment and sign-off transitions afterward. Successful completion is printed by the CLI and appears in the dashboard through its existing polling. If the retry fails, record failure for the new thread and leave the claim for another explicit operator decision. There is no automatic retry loop or backoff scheduler.

Keep these boundaries:

- Ordinary `uv run -m agent` remains waiting-only and never picks up failed in-progress claims automatically. Ordinary `uv run -m agent CLM-1001` retains its waiting-only behavior.
- `--retry` requires exactly one claim ID. `uv run -m agent --retry` is a usage error and changes no claim. The retry flag cannot be used to retry the whole queue.
- An old failure from a previous attempt is insufficient. A current healthy in-progress run, a waiting claim, or a run with no recorded failure cannot be retried. Missing activity after a crash or network outage does not prove failure; those cases still require investigation.
- A failure recorded after a decision does not permit re-decision. Preserve the existing decision and use the existing handler sign-off or payment-only retry flow as applicable. Never clear a decision, sign-off or payment to make a claim eligible.
- Retain the four existing queue states. Track current-attempt failure separately from the claim's queue state. Retrying must not briefly return the claim to `waiting`, where another CLI queue worker could take it.
- Tests use stub models and isolated databases. No evaluation data, durable execution service, cloud resource, real payment or additional model provider is introduced.

### Phase 7 — Persist terminal failure for the current attempt

Make a recorded `run_failure` an authoritative end to an attempt, rather than only a display event. Store a current-attempt failure flag alongside the claim's current thread. This provides a transactional eligibility check and prevents an old failed process from continuing to mutate the claim.

Implementation approach:

- Add a persisted `run_failed` boolean to claim storage and the typed claim response. Set it to false on a normal start and true when recording the first `run_failure` for the owning thread, in the same transaction as the event insert.
- Add a repeatable migration for existing pilot databases. Preserve all business records, decisions, payments and activity. Backfill the failure flag from `run_failure` events for the claim's current thread only. A recorded decision still makes that claim ineligible for a processing retry.
- Reject further agent decisions and tool action/result writes from a failed attempt, even before a retry is accepted. Reject all writes bearing a retired thread after ownership changes. Repeated failure reports must not reopen an attempt or duplicate its terminal failure event.
- Existing failures after a recorded decision must leave the decision and payment workflow intact. Handler payment retry remains available for an approved unpaid decision.

Success criteria:

- [x] Migration tests cover a fresh database and an existing database with failures, decisions and payments; running the migration twice preserves all records and flags.
- [x] Tests show a current-thread `run_failure` sets `run_failed` and persists the event atomically, while a different thread cannot mark the current run failed.
- [x] A failure belonging only to an earlier thread does not mark the current attempt failed. Current-attempt failure and full history survive database reopening.
- [x] Tests reject a decision or tool action/result after that attempt is marked failed; duplicate failure reports cannot create multiple terminal events or change ownership.
- [x] A failure recorded after a decision preserves that decision, sign-off and payment, and does not enable re-decision.
- [x] `npm run check:python` passes without weakening existing checks or coverage thresholds.

### Phase 8 — Add an atomic retry reservation API

Add `POST /api/claims/{claim_id}/retry`, operation ID `retry_claim`, with a one-line docstring, a typed claim response and two required body fields:

```json
{
  "failed_thread_id": "the-thread-the-operator-observed-failing",
  "thread_id": "a-fresh-thread-generated-by-the-cli"
}
```

This endpoint reserves a new attempt; model execution remains in the CLI. Return HTTP 200 after committing the reservation. Return 404 for an unknown claim, 422 for malformed input and 409 for stale or ineligible requests.

Inside one SQLite write transaction:

1. Require `state == in_progress`, the supplied failed thread to equal the current thread, and a persisted failure flag backed by a `run_failure` event for that thread.
2. Require no decision, sign-off or payment. Require the replacement thread ID to be different from every prior thread ID for this claim.
3. Set the current thread to the replacement, clear only the current-attempt failure flag, and retain `in_progress` and all evidence/history.
4. Append a backend-owned retry event identifying the previous failed thread and its failure event, followed by the new thread's run-start event. Do not expose retry as an agent tool.

Bind payment requests to their approved decision's thread by adding a required `decision_thread_id` field to the existing payment request. Update the agent payment tool and dashboard payment caller to supply it, and reject mismatches transactionally. This prevents a delayed payment request from a retired attempt from paying a replacement attempt's decision. Existing amount, duplicate-payment and human sign-off checks still apply; a handler may retry payment for the same approved decision after a later operational failure.

Success criteria:

- [x] A failed, undecided in-progress claim can be reserved once for a fresh thread. Its evidence is unchanged, its state remains `in_progress`, and the old failure plus new retry/start events remain in order.
- [x] API tests reject waiting claims, healthy in-progress claims, failures from earlier threads, unknown IDs, reused replacement thread IDs and any claim with a decision, sign-off or payment. Rejections leave storage and activity unchanged.
- [x] Concurrent retry requests observing the same failed thread produce one successful reservation and one conflict. A stale CLI cannot replace a newer running or failed attempt.
- [x] Old-thread decision, activity and failure writes cannot change the replacement attempt. Payment tests prove an old `decision_thread_id` cannot pay a new decision, including for the same amount.
- [x] Updated agent and dashboard payment callers pass the required decision thread. Existing $999.99, $1,000.00 and $1,000.01 boundary, sign-off and payment-only retry tests still pass.
- [x] OpenAPI tests verify the retry operation ID, docstring and required inputs, plus the revised payment schema. `npm run check:python` and `npm run check:ts` pass with existing thresholds intact.

### Phase 9 — Execute explicit CLI retries through the shared agent

Separate the normal start reservation from the existing model-execution body internally. Keep `run(claim_id, thread_id)` for ordinary starts, and share its evidence/tool/decision execution logic with retries. The retry command must consume its already reserved thread without posting a second start request.

Before reserving, validate the local model configuration and load the backend instructions so obvious setup or connectivity failures do not unnecessarily consume the failed attempt. The backend remains the authority for retry eligibility. Generate one fresh thread ID per command invocation, submit the observed failed thread and the fresh thread to the retry endpoint, then execute only after a successful response.

Success criteria:

- [x] CLI parsing tests cover the existing single-claim and queue forms, `uv run -m agent CLM-1001 --retry`, and rejection of `--retry` without a claim ID.
- [x] A stub-driven integration test fails an initial run, invokes the explicit retry, then saves a valid decision through API-backed tools. It observes distinct threads, one new reservation/start and preserved failure history, without direct CLI database access.
- [x] A replacement attempt that fails records its own failure, exits nonzero and remains eligible only for another explicit retry using that newer failed thread.
- [x] Ineligible, stale and competing CLI requests report the conflict and invoke no model. Missing configuration leaves the existing failed attempt untouched.
- [x] A lost or ambiguous reservation response does not trigger a blind repeat request or model execution. The CLI reports uncertainty and directs the operator to inspect the persisted thread and activity. A crash after reservation can still leave an in-progress claim without a failure event; durable recovery is outside this extension.
- [x] Normal queue mode continues to process waiting claims in source order and skips failed or healthy in-progress claims. The existing CLI failure-continuation behavior and unique thread IDs remain covered.
- [x] `npm run check:python` passes with stub models only and all existing coverage thresholds intact.

### Phase 10 — Verify recovery and update the handover

Confirm the retry command works with the real local API and that the existing dashboard displays attempt history and the eventual outcome through polling. Retain the dashboard's current controls; only its payment request needs the decision-thread field introduced above.

Success criteria:

- [x] An isolated Playwright journey opens a claim whose stub run has failed, invokes the CLI retry from the test process and observes new activity and a persisted decision without refreshing the page. Both failed and successful thread IDs remain visible.
- [x] End-to-end tests cover a second failed attempt, a stale retry request, and rejection of processing retry after an approval, decline or referral. A larger approval still needs human sign-off, and payment retry never starts a fresh claim decision.
- [x] Use the Playwright MCP server to inspect failure history, the replacement thread, live activity and the final decision/payment state at desktop and mobile widths, with no unexpected console errors or horizontal overflow.
- [x] `docs/STATUS.md` documents the exact CLI retry command, eligibility, fresh-attempt behavior, retained history, model-call costs, unchanged queue mode and the difference between processing retry and payment-only retry. It explains the unresolved abrupt-crash/ambiguous-reservation cases without recommending a blind reset.
- [x] Final `npm run check` passes Python, TypeScript and Playwright checks using isolated databases and stubs, with all thresholds and rules intact. Review the diff for secrets, unrelated changes, evaluation access and accidental implementation of the deferred dashboard trigger.
- [x] Check off only verified extension criteria, update status, and commit each implemented phase with the pre-commit hook enabled as required by `docs/PROCESS.md`. Nothing is pushed.

Implementation verification — December 24, 2026: phases 7–10 completed with hooks enabled. `npm run check` passes 76 Python tests (99.39% coverage), 11 component tests (98.98% statement coverage) and nine isolated Playwright journeys. Browser MCP inspection confirmed retained failure history, a fresh retry thread, polling updates, desktop/mobile layouts and sign-off/payment enforcement. Verification used only scripted models and temporary databases. No real claims or models were run, and the dashboard-trigger addendum remains deferred. No changes were pushed.

## Local claim reset extension

Status: implemented and verified. This section records the terminal reset command added at the student's request. It is an explicit local administration action, separate from retrying one failed claim. No reset API or dashboard reset control is included.

### Phase 11 — Reset all claim processing state from the terminal

Allow the operator to start a fresh local processing demonstration while preserving the existing business records. Stop all agent commands and the backend/dashboard before running the reset.

Preview the affected counts without changing data:

```text
uv run -m backend.reset_claims --dry-run
```

Reset all claims:

```text
uv run -m backend.reset_claims
```

Use the existing `undercover.sqlite3` in the working directory by default, or the path in the process environment variable `DATABASE_PATH`. An explicit path takes precedence:

```text
uv run -m backend.reset_claims --database path/to/claims.sqlite3
```

Before a real reset, create a complete SQLite backup beside the database with a unique filename and print its location. In one transaction, return every claim to `waiting`, clear its thread ID, failure flag, decision, payout, sign-off and simulated payment, and remove agent activity. Clear these fields together so old processing results cannot conflict with a fresh agent run.

Preserve claim IDs, evidence, queue order, policies, customers and their prior claim history, plans, handlers, wording and instructions. This command resets processing state; it does not reload changed seed files. Require an existing initialized pilot database, and keep the reset offline with no backend API call or model invocation.

Success criteria:

- [x] `uv run -m backend.reset_claims` executes as a Python module using commands compatible with macOS and Windows terminals. Terminal smoke checks against a temporary seeded database report `Reset 25 claims to waiting.`
- [x] Tests verify all claims become `waiting` with null thread, decision, payout, sign-off and payment fields, a false failure flag and no agent activity. Reopening and initializing the database preserves the reset state.
- [x] Tests compare all business records before and after the reset and confirm they are unchanged. The backup retains the original processing results and activity as well as the business records.
- [x] `--dry-run` reports affected counts, changes no data and creates no backup. The terminal smoke check exercises this command before the real reset on an isolated fixture.
- [x] Tests cover `DATABASE_PATH`, explicit database paths, repeat resets with distinct backups, and missing or unrelated databases returning nonzero without creating a missing file or changing unrelated data.
- [x] An injected SQLite update failure rolls back the reset, including activity deletion, and leaves the pre-reset backup available.
- [x] An API schema test confirms no reset route is exposed. No dashboard reset control or agent reset tool is added.
- [x] `docs/STATUS.md` and the README document the command, stop-services requirement, automatic backup, cleared processing data, preserved business records, dry run and database selection.
- [x] `npm run check` passes with the original rules and thresholds intact: 87 Python tests (99.28% coverage), 11 component tests (98.98% statement coverage) and nine Playwright journeys. Reset verification uses temporary databases only; the working queue is not reset.

Implementation reference: `backend/reset_claims.py`, with six reset tests in `backend/tests/test_reset.py`; committed as `4597bf8` with the pre-commit hook enabled. The full check ran in an isolated copy to leave the running local application undisturbed. This plan update documents the completed feature and does not execute a reset. Nothing is pushed.
