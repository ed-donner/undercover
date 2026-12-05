# Plan: the claims pilot

Builds the pilot in `docs/SPEC.md`: a backend that holds UnderCover's records and enforces the payment rule, the UnderCover Agent that works the queue from the command line, and a dashboard where the team watches it.

## Approach

- **The backend is the system of record and the rule-keeper.** SQLite, seeded from `data/`. The $1,000 sign-off rule lives in the payment operation, not in the agent's prompt, so the system blocks an over-limit payment however the agent behaves.
- **The agent only sees what the API gives it.** Every tool is a thin wrapper over one backend operation, and its instructions come from the API too. Nothing in the backend reads `data/evals/` or `data/security/`, and a test proves it.
- **Steps are recorded as they happen.** The agent posts each tool call and result to the backend, and the dashboard polls them. Simple, no websockets.
- **One small model call per tool step.** The model works from the policy wording alone (no claims manual), as the spec says. It reads its model and gateway from `.env` (`CAIMEX_*`, falling back to `OPENROUTER_*`).
- **The dashboard reads, plus one action.** Queue, claim detail, live steps, instructions. The only write is a handler's sign-off on an over-limit approval, since that is how a claim leaves "waiting for sign-off".

### Claim states

`waiting` -> `in_progress` (agent picks it up) -> `decided` (decline, refer, or approve with payout of $1,000 or less, paid) or `waiting_for_signoff` (approve over $1,000) -> `decided` (a handler signs off and the payment is made).

### Prerequisites

- `npm install` at the repo root (node_modules is not installed yet).
- `.env` holds `CAIMEX_API_KEY`, `CAIMEX_BASE_URL` and `CAIMEX_MODEL`. Tests never call a model.

## Phase 1: Records and read API

The database, the seed and the operations that read records.

- `backend/db.py`: SQLite at `backend/undercover.db` (gitignored), tables for claims, policies, customers, plans, handlers, decisions, payments, steps.
- `backend/seed.py`: `uv run -m backend.seed` rebuilds the database from `data/claims.json`, `policies.json`, `customers.json`, `plans.json`, `handlers.json` and `company.json`. Every claim starts `waiting`.
- `backend/instructions.md`: the agent's instructions, served by the API.
- Read operations, each with an `operation_id`, a one-line docstring and no optional inputs: `list_claims`, `get_claim`, `get_policy`, `get_customer_history` (claim history only, no contact details), `get_plan`, `get_policy_wording`, `get_instructions`, `list_handlers`.

Success criteria:

- [x] `uv run -m backend.seed` prints that it loaded 25 claims, 50 policies, 49 customers, 3 plans and 3 handlers.
- [x] `curl localhost:8000/api/claims` returns 25 claims, each with `claim_id`, `customer_name`, `claim_type`, `amount_claimed` and `status: "waiting"`, in queue order (CLM-1001 first).
- [x] `curl localhost:8000/api/claims/CLM-1001` returns the story, the three items, the documents and `status: "waiting"`.
- [x] `curl localhost:8000/api/policies/POL-2001` returns plan `premium`, the trip and `trip_cost: 3100.0`.
- [x] `curl localhost:8000/api/customers/CUS-3001/history` returns CLM-0412 and no email, phone, address or date of birth.
- [x] `curl localhost:8000/api/plans/premium` returns the limits, including `deductible: 50.0`.
- [x] `curl localhost:8000/api/policy-wording` returns the wording with sections 1 to 12; `curl localhost:8000/api/instructions` returns the instructions.
- [x] Unknown ids return 404.
- [x] A test asserts every route in the OpenAPI schema has an `operation_id` and a docstring summary, and no optional parameters.
- [x] A test asserts the seed never opens anything under `data/evals/` or `data/security/`, and no response contains a field from the evaluation set.
- [x] `npm run check:python` passes with coverage of 80% or more.

## Phase 2: Decisions, payments and the sign-off rule

The operations that change a claim, with the rule enforced in the backend.

- `start_claim(claim_id)`: `waiting` -> `in_progress`.
- `record_decision(claim_id, decision, payout, reason, policy_section)`: decision is `approve`, `decline` or `refer`; payout is 0 unless approve. Decline and refer go to `decided`. An approve stays `in_progress` until paid, or goes to `waiting_for_signoff` when the payout is over the limit in `company.json`.
- `pay_claim(claim_id, amount)`: a separate operation, as the tech stack requires. Refused with 409 when there is no approve decision, when the amount differs from the approved payout, or when the payout is over $1,000 without a sign-off. Paying within the limit moves the claim to `decided`.
- `sign_off(claim_id, handler_id)`: only for `waiting_for_signoff`. Records the handler, makes the payment and moves the claim to `decided`.
- `add_step(claim_id, kind, content)` and `list_steps(claim_id)`: the agent's step log.
- `reset_claim(claim_id)`: back to `waiting`, clearing its decision, payment and steps, so a claim can be rerun.

Success criteria:

- [x] Tests cover every transition above and every refusal: paying before a decision, paying the wrong amount, paying $1,250.00 without a sign-off (409, claim stays `waiting_for_signoff`, no payment row), signing off a claim that isn't waiting, and an unknown handler.
- [x] Through `curl`: approve CLM-1001 for $420.00, pay it, and `GET /api/claims/CLM-1001` shows `decided` with the decision, reason, policy section and payment.
- [x] Through `curl`: approve a claim for $1,250.00; `pay_claim` returns 409 with a message that a handler must sign off; `sign_off` with HND-01 returns the claim as `decided`, paid $1,250.00 and signed off by Dana Whitfield.
- [x] `reset_claim` returns the claim to `waiting` with no decision, payment or steps.
- [x] `npm run check:python` passes.

## Phase 3: The UnderCover Agent

The agent works one claim, or the whole queue, through the API alone.

- `agent/main.py`: `run(claim_id, thread_id)` stays the one entry point. It fetches the instructions from the API, starts the claim and runs `create_agent` with tools that each wrap one operation: `get_claim`, `get_policy`, `get_customer_history`, `get_plan`, `get_policy_wording`, `record_decision`, `pay_claim`.
- A callback records each model reply and tool call as a step, so the dashboard can follow along.
- `agent/__main__.py`: `uv run -m agent` works every `waiting` claim in queue order; `uv run -m agent CLM-1001` works one claim.
- `backend/instructions.md`: decide from the policy wording, work out the payout from the plan's limits and deductible, explain in two or three sentences, cite the section, record the decision, then pay an approved claim.
- The model and gateway come from `.env`, as now.

Success criteria:

- [x] Stub-model tests (no model calls): a scripted run that approves and pays CLM-1001 leaves it `decided` with steps recorded; a scripted run that tries to pay $1,250.00 leaves the claim `waiting_for_signoff` with the 409 recorded as a step; a scripted decline leaves it `decided` with no payment.
- [x] A test asserts the agent's tools only call backend URLs and no tool reads files from `data/`.
- [x] `uv run -m agent CLM-1001` against the running backend and the live CAIMEx model prints a decision, payout and reason, and `GET /api/claims/CLM-1001` shows it `decided` with steps.
- [x] `uv run -m agent` with three claims reset to `waiting` (and the rest marked decided by a helper in the test setup) works them in queue order and leaves none `in_progress`.
- [x] `npm run check:python` passes.

## Phase 4: Dashboard, the queue and a claim

The screens for the queue and one claim, in the brand.

- Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts; light page `#F0F4F5` with white rounded panels and no outlines.
- Queue page: a count for each state and a table of claims with id, customer, type, amount claimed and a state badge (waiting Cerulean, in progress Marigold, waiting for sign-off Coral, decided Sea Green), money as $1,250.00.
- Claim page: the story, items, documents and policy summary, and the decision panel with decision, payout, reason, policy section and payment state.
- Simple hash routing (`#/claims/CLM-1001`), no router library. A typed API client in `dashboard/src/api.ts`, strict TypeScript, no `any`.

Success criteria:

- [x] Vitest tests with a mocked fetch cover the queue table, the state counts, the money format and the claim page with and without a decision.
- [x] With the Playwright MCP server, `http://localhost:5173` shows 25 claims and the state counts; clicking CLM-1001 opens its story, items and documents.
- [x] After `uv run -m agent CLM-1001`, the claim page shows the decision, payout, reason and policy section.
- [x] `npm run check:ts` passes with coverage of 80% or more.

## Phase 5: Live steps, sign-off and instructions

What the agent is doing, the one handler action, and the read-only instructions.

- Claim page: a steps panel that polls `list_steps` every two seconds while the claim is `in_progress`, showing each tool call and result in order.
- For `waiting_for_signoff`: a handler picker and a Sign off button that calls `sign_off` and shows the payment.
- Instructions page: the agent's instructions rendered read only, with no edit control.

Success criteria:

- [x] Vitest tests cover the steps list, polling that stops once the claim leaves `in_progress`, the sign-off flow and the instructions page.
- [x] With the Playwright MCP server, while `uv run -m agent CLM-1001` runs, the steps panel fills in step by step without a reload.
- [x] With the Playwright MCP server, a claim set up as approved for $1,250.00 shows Waiting for sign-off; signing off as Dana Whitfield shows it Decided and paid $1,250.00.
- [x] The instructions page shows the same text as `GET /api/instructions` and has no input or edit button.
- [x] `npm run check:ts` passes.

## Phase 6: End-to-end tests and handover

- Playwright tests against a freshly seeded database, with claim states set through the API (no model): the queue, a claim page, a decided claim's decision panel, the sign-off flow and the instructions page.
- `README`-level run instructions in `docs/STATUS.md`: seed, `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, reset a claim.

Success criteria:

- [x] `npm run e2e` passes, including the sign-off test that shows a $1,250.00 payment blocked until sign-off.
- [x] A live run of `uv run -m agent` over the full queue finishes with every claim `decided` or `waiting_for_signoff`, none `in_progress`, and no payment over $1,000 without a sign-off.
- [x] `docs/STATUS.md` describes what is built and how to run it.
- [x] `npm run check` passes end to end.

## Not in this plan

Following the spec: the claims manual, sign-in, real payments and messages to customers. Scoring the agent against `data/evals/` is for a later build; nothing here reads it.
