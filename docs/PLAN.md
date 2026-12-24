# Pilot implementation plan

## Goal and scope

Build the claims pilot in `docs/SPEC.md` from the existing hello-world skeleton: a FastAPI/SQLite backend, a React dashboard for handlers, and a LangChain agent on OpenRouter. The backend owns records, workflow state, instructions and simulated payments. The agent reaches these only through the backend API.

The pilot uses the 25 claims in `data/claims.json`. Import only the explicitly named business files needed below; never scan all of `data/`. Do not open or serve `data/evals/`, the held-out claims, the claims manual or the separate security fixture. Customer claim history is available, but the agent's decision instructions use the policy wording alone, without adding manual-only rules.

Keep the existing quality checks and 80% Python and TypeScript coverage thresholds. All automated tests use a stub model and isolated test databases; they require no OpenRouter key and make no model calls. No sign-in, real payments, customer messages, evaluations, cloud resources or later-day features are included.

## Workflow and API approach

- Queue states: `waiting`, `in_progress`, `waiting_for_sign_off`, `decided`. Map seed status `open` to `waiting`, retaining the original queue order.
- Store the decision (`approve`, `decline`, `refer`) separately from queue state and payment state. An approval over $1,000 remains an approval while it waits for sign-off. A referral is a completed agent decision for a handler to consider.
- An approved payout of $1,000 or less can be paid immediately. A larger approval must wait for an eligible handler's sign-off. Payment is a separate backend operation with a required amount, and succeeds only for the approved amount. Use integer cents internally and explicit USD amounts in API responses and the UI.
- Sign-off records a handler and the specific approved decision and amount. The agent has no sign-off tool. With no sign-in in this pilot, selecting a handler is an operational record, not authenticated identity.
- Store ordered, timestamped activity events with claim and thread IDs: run started, tool action, tool result summary, decision, payment, sign-off and run failure. Show concise operational activity without storing or displaying private model reasoning.
- Use simple polling for queue, detail and activity updates. Run the agent from the command line; a dashboard dispatcher or run button is outside this pilot.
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

All six implementation phases are committed with hooks enabled. No changes were pushed. The dashboard-trigger addendum was not implemented. Tests make no live model calls and do not establish live model decision accuracy. See `docs/STATUS.md` for operation and limitations.
