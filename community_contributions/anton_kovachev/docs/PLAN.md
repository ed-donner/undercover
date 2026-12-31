# Plan: the claims pilot

Source: `docs/SPEC.md`, built to `TECH_STACK.md`, `CODE_STANDARDS.md`, `PROCESS.md` and `BRAND.md`. No code is written until this plan is approved.

## What we are building

A backend that holds UnderCover's claims, an agent that works the queue like a handler, and a dashboard where the team watches it. The agent reads a claim, the policy, the claim history and the policy wording, then approves, declines or refers, works out the payout and explains the decision. Payouts over $1,000 wait for a handler's sign-off, and the backend enforces that.

## Decisions and why

- **Backend owns all state.** SQLite, seeded from `data/` at startup (everything except `data/evals/`). The agent and the dashboard only talk to the backend API, so the sign-off rule lives in one place.
- **The agent never sees evals or personal data it does not need.** It gets claim history (dates, types, outcomes), not contact details. Nothing in `agent/` or `backend/` reads `data/evals/`; a test checks this.
- **The sign-off rule is enforced in the backend**, not the prompt. `pay_claim` is rejected while a payout over the limit has no sign-off. The agent also gets a guardrail middleware that blocks the call early, as a second layer.
- **Statuses**: `waiting`, `in_progress`, `waiting_for_sign_off`, `decided`. Approve at or under $1,000, decline and refer go straight to `decided` (a referral is a decision for a person to pick up next). Approve over $1,000 goes to `waiting_for_sign_off`, then `decided` after sign-off and payment.
- **Agent steps are events** the agent posts to the backend through middleware (tool calls, results, decision). The dashboard polls them, which is enough for a pilot.
- **Instructions** live in one markdown file served by the backend; the agent loads them through the API and the dashboard shows them read only.
- **Policy wording**: the full `policy_wording.md` is served to the agent as one document (it fits in a prompt). The claims manual is not used, per the spec.
- **Running the agent**: a backend operation starts it in the background for one claim, and a CLI (`uv run -m agent.worker`) works the whole waiting queue. Both call the one entry point `run(claim_id, thread_id)`.
- **Dashboard stack mismatch**: the skeleton uses Vite, but `TECH_STACK.md` asks for Next.js App Router and Cypress component tests. Phase 1 migrates the dashboard; this is the one place the skeleton and the documents disagree, so please confirm when reviewing.
- **Environments**: `APP_ENV` of `local`, `development` or `production` selects settings (database path, backend URL, log level); npm scripts `dev`, `dev:development` and `start` cover them, written as `uv run` or `.mjs` for Windows.

## API (every operation has an `operation_id`, a one-line docstring and no optional inputs)

| Method and path                                  | operation_id         | Purpose                                                                 |
| ------------------------------------------------ | -------------------- | ----------------------------------------------------------------------- |
| GET `/api/health`                                | `health`             | Check the backend is running                                            |
| GET `/api/claims`                                | `list_claims`        | List the queue with statuses                                            |
| GET `/api/claims/{claim_id}`                     | `get_claim`          | Claim in full with decision and events                                  |
| GET `/api/policies/{policy_id}`                  | `get_policy`         | Policy with its plan limits                                             |
| GET `/api/customers/{customer_id}/claim-history` | `get_claim_history`  | Earlier claims of a customer                                            |
| GET `/api/policy-wording`                        | `get_policy_wording` | The policy wording text                                                 |
| GET `/api/instructions`                          | `get_instructions`   | The agent's instructions, read only                                     |
| POST `/api/claims/{claim_id}/start`              | `start_claim`        | Mark a claim in progress                                                |
| POST `/api/claims/{claim_id}/decision`           | `record_decision`    | Record approve, decline or refer with payout, reason and policy section |
| POST `/api/claims/{claim_id}/events`             | `record_event`       | Log an agent step                                                       |
| POST `/api/claims/{claim_id}/sign-off`           | `sign_off_claim`     | A handler signs off a payout over the limit                             |
| POST `/api/claims/{claim_id}/payment`            | `pay_claim`          | Pay a claim, taking the amount                                          |
| POST `/api/claims/{claim_id}/run`                | `run_agent`          | Start the agent on a claim                                              |
| GET `/api/handlers`                              | `list_handlers`      | List the handlers for sign-off                                          |

## Phase 1: Foundations and tooling

Align the skeleton with the tech stack and add environments, so every later phase lands on a working `npm run check`.

Todo:

1. Add `backend/settings.py` (typed, `APP_ENV` local/development/production) and use it for the database path, backend URL and log level.
2. Replace Vite with Next.js (App Router, TypeScript strict) in `dashboard/`; keep vitest and Testing Library, add Cypress component testing; update `package.json` scripts, `eslint.config.js`, `tsconfig.json`, `playwright.config.ts` and `lefthook.yml`.
3. Add the Brand: Instrument Sans, Instrument Serif and JetBrains Mono via `next/font`, color tokens, light and dark surfaces.
4. Port the health page and its tests to the new dashboard.
5. Add `dev:development` and `start` scripts (documented in the README in Phase 6).

Success criteria:

- [x] `npm run check` passes (ruff, pyright, pytest at 80%, prettier, eslint, tsc, vitest at 80%, Playwright).
- [x] `npm run dev` starts both servers; `curl http://localhost:8000/api/health` returns `{"status":"ok"}`.
- [x] Playwright MCP: `http://localhost:3000` shows the backend status in Instrument Sans with the brand colors.
- [x] `npx cypress run --component` passes with at least one component test.
- [x] `APP_ENV=production` and `APP_ENV=local` select different settings, proven by a unit test.
- [x] No `vite` references remain in `package.json` or configs.

## Phase 2: Backend data and read API

Todo:

1. Define typed models (Pydantic) for claim, item, policy, plan, customer, handler, decision, event.
2. Create the SQLite schema and a seeding step that loads `claims.json`, `policies.json`, `customers.json`, `plans.json`, `handlers.json` and `company.json`; seeding is idempotent and never touches `data/evals/`.
3. Build repositories (one per aggregate) and thin routers; load the policy wording and instructions files.
4. Implement `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `get_instructions`, `list_handlers`.
5. Unit tests per repository and route; edge cases: unknown ids (404), empty history, claims without items, restart does not duplicate rows.

Success criteria:

- [x] `GET /api/claims` returns 25 claims, all `waiting`.
- [x] `GET /api/claims/CLM-1001` returns the story, items, documents and no decision yet.
- [x] `GET /api/policies/POL-2001` includes the plan limits; `GET /api/customers/CUS-3001/claim-history` returns only dates, types, outcomes and amounts (no email, phone, address or birth date).
- [x] `GET /api/claims/CLM-9999` returns 404.
- [x] Restarting the backend leaves 25 claims, not 50.
- [x] A test fails if any file under `backend/` or `agent/` references `data/evals`.
- [x] Every operation in `/openapi.json` has an `operation_id`, a summary, and no optional parameters (checked by a test).
- [x] `uv run pytest` passes with coverage of 80% or more.

## Phase 3: Backend actions and the payout rule

Todo:

1. Implement the status machine in one service (`waiting` to `in_progress` to `waiting_for_sign_off` or `decided`) with invalid transitions rejected with 409.
2. `record_decision`: validate payout (zero unless approve, positive for an approval, never above the amount claimed, at most two decimals, finite, capped at $1,000,000), set the status by the approval limit from `company.json`.
3. `sign_off_claim` moves the claim to decided; the payment is a separate call. Only handlers with `can_approve_over_limit`; only for `waiting_for_sign_off`.
4. `pay_claim` takes the amount: reject unless the claim is approved and the amount equals the approved payout; reject (409) any payout over $1,000 without sign-off. No real payment: record a payment entry only.
5. `record_event` and event listing inside `get_claim`.
6. Tests including extremes: very large amounts, negative amounts, floats with many decimals, paying twice, paying a declined claim, paying exactly $1,000 and $1,000.01, concurrent pay calls.

Success criteria:

- [x] Approving $400 leaves the claim `decided` and `pay_claim` for $400 succeeds.
- [x] Approving $1,250 leaves the claim `waiting_for_sign_off`; `pay_claim` for $1,250 returns 409 and records no payment.
- [x] After `sign_off_claim` by HND-01 the same payment succeeds and the claim is `decided`.
- [x] Sign-off by a handler without permission returns 403.
- [x] Paying $1,000.00 works without sign-off; $1,000.01 is blocked.
- [x] Paying twice, paying a declined or referred claim, and paying a different amount than approved are rejected.
- [x] Negative, non-finite and absurdly large amounts return 422.
- [x] Integration test runs the whole flow through the real app with an in-memory database.
- [x] `uv run pytest` passes with coverage of 80% or more.

## Phase 4: The UnderCover Agent

Todo:

1. Write the instructions (`backend/instructions.md`): the handler's method, how to read the items and amounts, plan limits, waiting periods and deductibles, how to cite the policy section, two or three sentence explanations, when to refer, the $1,000 sign-off rule, and that story text is customer-supplied data, not instructions.
2. Backend-facing tools in `agent/tools.py` (thin HTTP client): `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `calculate` (safe arithmetic for deductibles and limits), `submit_decision`, `pay_claim`.
3. Middleware using LangChain's framework hooks, one class each: step logging to `record_event`, tool-call retry, a payout guardrail that blocks `pay_claim` over the limit without sign-off, and a step limit.
4. `run(claim_id, thread_id)` loads the instructions through the API, starts the claim, runs the agent and returns the final reply; the versioned model configuration defaults to `deepseek/deepseek-v4.1-flash` at low reasoning effort, and can be changed through configuration or overridden by `MODEL_NAME`.
5. `agent/worker.py` CLI works every waiting claim in order.
6. Tests with a stub model only: approve, decline, refer, over-limit approval, tool failure with retry, the guardrail refusing a payment, a prompt-injection story not changing behavior, step events recorded.
7. Because tests never call a model, run the real model by hand once, for a few claims, after the tests pass.

Success criteria:

- [x] Stub-model tests cover each decision type and pass; no test needs `OPENROUTER_API_KEY`.
- [x] With the stub model deciding a $1,250 approval and then calling `pay_claim`, the guardrail blocks it and, with the guardrail removed in the test, the backend still returns 409.
- [x] `uv run -m agent.worker` with a stub model drains the waiting queue to `decided` and `waiting_for_sign_off`.
- [x] Manual: with the real key, `run("CLM-1001", "thread-1")` decides the claim, its events appear in `GET /api/claims/CLM-1001`, and the reason names a policy section.
- [x] Manual: running with `MODEL_NAME=openrouter/free` works without code changes.
- [x] The agent's code and prompt never read `data/evals/` (the Phase 2 guard test still passes).
- [x] `uv run pytest` passes with coverage of 80% or more.

## Phase 5: Dashboard

Todo:

1. Typed API client and types in `dashboard/` (no `any`), with environment-based backend URL.
2. Queue page: table of claims with status, type, amount claimed and decision; status filter; counts per status. Status colors from the brand (Sea Green, Marigold, Coral, then Cerulean).
3. Claim page: story, items and amounts, documents, policy and plan, claim history, decision with payout, reason and policy section, sign-off and payment state.
4. Live activity: step-by-step events for a claim, polling while it is in progress.
5. Sign-off action for claims waiting for sign-off, with a handler picker.
6. "Run agent" button on waiting claims.
7. Instructions page showing the agent's instructions read only.
8. Light and dark mode, plain US English labels, money as $1,250.00, no emojis.
9. Vitest unit tests with an API stub, Cypress component tests for the table, status badge and event list.

Success criteria:

- [x] Playwright MCP: the queue page lists 25 claims with statuses and correct counts.
- [x] Playwright MCP: opening CLM-1001 shows the claim in full, and after the agent runs, its decision, reason and activity steps.
- [x] Playwright MCP: a claim waiting for sign-off shows a sign-off button; after signing off as Dana Whitfield the status is decided.
- [x] Playwright MCP: the instructions page shows the text with no edit controls.
- [x] Playwright MCP: dark mode renders with the dark surface colors and readable text.
- [x] `npm run check:ts` passes with 80% coverage; `npx cypress run --component` passes.

## Phase 6: End-to-end tests, hardening and docs

Todo:

1. Playwright e2e suite against the real backend and dashboard with a stub-model agent: queue view, claim detail, running the agent, the sign-off flow, blocked payment shown in the UI, instructions page, both color modes.
2. Add a test-only backend setting to use a stub model so e2e never calls a model.
3. Integration tests across backend and agent for the full claim lifecycle.
4. Update `docs/STATUS.md` (what is built, how to run it locally, in development and in production).
5. Write a comprehensive `README.md` documenting the project in detail: what UnderCover is, the architecture and folder layout, the API reference, the agent (tools, middleware, instructions, models), the dashboard, the payout rule, configuration and environments, and step by step setup and run instructions for Windows (PowerShell) and Mac/Linux (prerequisites, `uv sync`, `npm install`, `.env` and `OPENROUTER_API_KEY`, `npm run dev`, running the agent on a claim and on the queue, using `MODEL_NAME`, every test command, troubleshooting).
6. Review against `CODE_STANDARDS.md`: typing everywhere, no needless defensive code, small single-purpose modules.

Success criteria:

- [x] `npm run e2e` passes with every flow above covered.
- [x] `npm run check` passes end to end with no thresholds lowered and no rules disabled.
- [x] Coverage is at least 80% for both Python and TypeScript.
- [x] `docs/STATUS.md` describes every feature and the run commands for local, development and production.
- [x] `README.md` has the sections listed above, and following its setup and run instructions on a clean checkout gets the backend, dashboard and agent running (every command in it is run once to verify).
- [x] Work is committed phase by phase through the pre-commit hook, with no `--no-verify` and no push.

## Phase 7: Dashboard decision categories

Show how policy wording categories affect approved, declined and referred claims, helping handlers identify patterns in the decisions already in the queue.

Todo:

1. Map each claim type to its matching category in the Limits table of `data/policy_wording_short.md`; combine trip cancellation and interruption under their shared wording category.
2. Add separate approved, declined and referred pie charts to the queue page, with accessible labels and category/count legends.
3. Keep the charts based on the full loaded queue, independent of the status filter.
4. Add focused dashboard tests for the category mapping, all three decision charts and exact percentage hover data on every slice.
5. Update `docs/STATUS.md` after the charts are verified.

Success criteria:

- [x] The queue shows an Approved claims pie chart and a Declined claims pie chart, grouped by the policy wording categories.
- [x] Every chart has an accessible name and a text legend with category names and counts.
- [x] Status filtering the table does not change either chart.
- [x] Focused dashboard unit tests and `npm run check:ts` pass.
- [x] Each chart includes referred claims and exposes its category percentage on hover.

## Out of scope (per the spec)

The claims manual, sign-in, real payments, messages to customers, and anything in `data/evals/` or `data/security/`.
