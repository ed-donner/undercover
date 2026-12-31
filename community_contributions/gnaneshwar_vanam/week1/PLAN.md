# Pilot plan

Build the pilot from the health-check skeleton: a SQLite claims API, an UnderCover Agent, and a handler dashboard. The agent will read each claim, its policy, the customer's claim history and the policy wording; decide to approve, decline or refer; calculate an approved payout; explain the decision in two or three sentences with the relevant policy section; and give the handler a follow-up question when missing information is behind a decline or referral.

Seed the 25 claims in `data/claims.json` and their related business records. Do not seed or expose the claims manual, `data/security/` or `data/evals/` to the agent. Use the queue answer key only through a separate evaluator after the agent is built; never put expected decisions in the database, agent context or tool responses. Keep the held-out claims for future generalization checks. Do not add sign-in, customer messages or external payment processing.

Keep the implementation simple and Windows-compatible. Use Python 3.12 through `uv run`, Node 26, strict TypeScript and no `any`. Avoid unnecessary comments and defensive code. Every backend API operation must have an `operation_id`, a one-line docstring and no optional inputs. The agent's default model remains `openai/gpt-6-luna` with low reasoning effort; `MODEL_NAME` may override it, and `OPENROUTER_API_KEY` stays in `.env`. Tests use stub models and never call a live model.

After each phase, verify its checkboxes, tick them in this file, update `docs/STATUS.md`, and commit the phase. Do not push. After the last phase, run `npm run check`.

## Phase 1: SQLite store and claim API

Replace the health-only backend with a SQLite store. Seed queue claims, policies, customers, plans, handlers, company settings and `data/policy_wording.md`. Preserve source queue order, map source claims to `waiting`, and seed idempotently without overwriting work already recorded in SQLite. Persist claim state, decisions, activity, handler sign-offs and simulated payment records across restarts.

Add API operations to list the queue and handlers, read one complete claim, return the read-only agent instructions and policy wording, start work, and record progress and a decision. Claim details must include the submitted story and documents, linked customer, policy and plan, relevant customer history, decision, follow-up and activity when present. Keep the existing health route. Return clear not-found responses for unknown claim IDs.

- [x] `uv run pytest -q` passes. Backend tests cover seed loading, idempotency, persistence across restart, source queue order, claim joins, state transitions and unknown IDs.
- [x] `GET /api/claims` returns HTTP 200 with 25 claims in stable source order, each initially `waiting`.
- [x] `GET /api/claims/CLM-1001` returns HTTP 200 with its documents, policy, plan, relevant customer claim history and policy wording.
- [x] `GET /api/instructions` returns the instructions and policy wording. It is read-only; no API operation can change them.
- [x] `GET /api/handlers` returns the three handlers that can sign off payouts.
- [x] Tests confirm the backend does not seed or return records from `data/evals/`, `data/security/` or `data/claims_manual.md`.
- [x] The generated API schema has an `operation_id` for every route; each route has a one-line docstring and no optional request inputs.
- [x] `GET /api/health` still returns HTTP 200 with `{"status":"ok"}`.

## Phase 2: Agent decisions and command-line runner

Replace the health-check agent with LangChain `create_agent` on OpenRouter. Preserve `run(claim_id, thread_id)`. The runner fetches claim context and read-only instructions through backend API calls before invoking the agent, then provides API tools to post step-by-step progress, record a decision and attempt a payout. The API is its only route to claim data and instructions. Build the command-line runner so `uv run -m agent` works every waiting claim in queue order and `uv run -m agent CLM-1001` works only that claim. The dashboard will call the same agent entry point through a backend work operation.

Store a structured decision with an approve, decline or refer outcome, payout when approved, a two- or three-sentence explanation, policy section and follow-up question when required. A follow-up is for the handler to use; the pilot sends no customer messages. Record understandable progress steps for loading claim context, reviewing the wording, deciding and recording the result.

- [x] Stub-model tests cover approve, decline and refer outcomes; payout calculation; policy section; two- or three-sentence explanation; missing-information follow-up; and ordered progress events.
- [x] Agent tests confirm claim data, instructions, progress and decisions all pass through the backend API, and no tool reads the manual, security claim or evaluation files.
- [x] CLI tests confirm `uv run -m agent` processes every waiting claim in stable order and `uv run -m agent CLM-1001` processes only that claim. Tests do not require an API key or make network calls.
- [x] `POST /api/claims/CLM-1001/work` accepts a claim, sets it to `in_progress` and schedules the shared agent entry point. Stub-model agent tests confirm progress, decision and payment operations pass through the backend API.
- [x] Tests confirm the default model and low reasoning effort, plus the `MODEL_NAME` override, without making a model request.
- [x] Atomic start tests confirm concurrent or repeated requests cannot schedule a claim twice.
- [x] A failed agent run returns an unfinished claim to `waiting` with a generic activity event. Tests confirm it does not reset a claim that already has a final decision.

## Phase 3: Handler sign-off and payment gate

Read the $1,000 approval limit from `data/company.json`. Keep the decision and payment separate: an approved claim over $1,000 remains approved but enters `waiting_for_sign_off`; sign-off records the selected handler and moves it to `decided`. A payout of exactly $1,000 does not need sign-off. Declined and referred claims finish as `decided` and cannot be paid.

The separate payment API operation takes a required amount. It records a local simulated payment only, and must accept only an approved payout for its exact approved amount. It must block payment above $1,000 until sign-off, even when the agent calls the payment tool. After sign-off, the handler can record the simulated payment. The backend sends no request to a payment provider.

- [x] `uv run pytest -q` passes. Backend tests cover amounts below, at and above $1,000, wrong amounts, declined and referred claims, repeated sign-off and payment, and payment persistence.
- [x] An over-limit approval is stored as approved with status `waiting_for_sign_off`. A payment attempt returns a blocked response, creates no payment record and leaves that status intact.
- [x] Sign-off records the selected handler. The exact approved amount can then be recorded as a simulated payment, and the claim status is `decided`.
- [x] An approval of exactly $1,000 can be paid without sign-off. Declines and referrals cannot be paid, and a payment amount that differs from the approved payout is rejected.
- [x] Stub-model agent tests confirm an attempted early payment cannot bypass the backend gate.

## Phase 4: Claims dashboard

Replace the health page with the handler dashboard. Show the full queue and its four states: `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`. A claim view must show the claim and documents, policy and plan, customer history, agent decision and reasons, cited section, payout, follow-up question, payment status and step-by-step activity. Let handlers start work, choose a handler to sign off, and record a simulated payment when allowed. Show agent instructions read-only. No sign-in is required.

Follow `docs/BRAND.md`: Neue Helvetica for headings and body, Instrument Serif for accents and JetBrains Mono for code, numbers and IDs. Use Green `#b5f777`, Marigold `#FFC145` and Coral `#F78C6B` for the first three adjacent statuses or series, then Cerulean `#118AB2` and Raspberry `#EF476F`; use Midnight `#073B4C` on light backgrounds and Sea Mist `#CDD8DB` on dark ones. Use the specified light and dark page surfaces, rounded panels without outlines, readable contrast for bright colors, no thin top rule or heavy gradients, US spelling, short labels and dollar amounts such as `$1,250.00`. Make the pages usable on desktop and mobile.

- [x] Dashboard component tests cover the four queue states, complete claim data, progress, decision details, missing-information questions, read-only instructions and sign-off/payment controls.
- [x] The queue table shows Approved, Rejected or Referred beside each claim's workflow status, and Pending when no decision is available. Component and end-to-end tests cover the decision column.
- [x] `npm run check:ts` passes, including Prettier, ESLint, strict `tsc` and Vitest with at least 80% coverage. No TypeScript `any` is introduced.
- [x] `npm run e2e` passes for opening a claim, starting a stubbed agent run, viewing progress and decision details, signing off an over-limit payout and recording its simulated payment. The test confirms payment stays hidden before sign-off.
- [x] With `npm run dev` running, use the Playwright MCP server to inspect the queue and claim detail pages at desktop and mobile widths. Confirm status labels, policy citation, activity, instructions and gated sign-off/payment controls are visible and usable, and check for browser console errors.

## Phase 5: Evaluation, end-to-end verification and handover

Add a separate evaluator that compares completed agent decisions with `data/evals/decisions.json`. Load the expected answers only inside the evaluator, after the agent prompt and rules are set. Report decision accuracy and payout matches separately, including the mismatched claim IDs. Do not expose expected answers to the agent. Keep `held_out_claims.json` and `held_out_decisions.json` out of the queue and unused for pilot tuning.

Update `docs/STATUS.md` as each phase is completed and finish it with what is built, setup requirements, the default and override model configuration, and the commands to run the dashboard and agent. Keep scripts Windows-compatible.

- [x] Evaluator fixture tests cover separate scoring, omit expected-answer details from reports, and verify that actual decisions are read only through `GET /api/claims`. Backend and agent tests confirm agent prompt data comes from backend endpoints and answer-key data is not seeded for agent access.
- [x] The evaluator reports decision and payout results separately against the queue answer key; it does not read held-out files or change claim decisions.
- [x] `uv sync` and `npm install` complete from the repository root.
- [x] `npm run check` passes: Python formatting, lint, type checks and pytest at 80% coverage; TypeScript formatting, lint, strict type checks and Vitest at 80% coverage; and Playwright end-to-end tests.
- [x] The Playwright MCP server verifies the stubbed waiting-to-decision flow and confirms an over-limit payment remains blocked until handler sign-off.
- [x] `docs/STATUS.md` includes `npm run dev`, `uv run -m agent` and `uv run -m agent CLM-1001`, and accurately describes the finished pilot.
