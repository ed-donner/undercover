# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds the claims queue and enforces the payment rule, the UnderCover Agent that works the queue, and a dashboard where the handlers watch it and sign off large payouts. It follows `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`.

## The approach

### Who enforces what

The backend owns every rule. The agent can only read and act through the API, so it can't skip a rule, and it can't pay a large claim on its own even if it tries. The agent only reasons: it reads the claim, decides and works out the payout. The dashboard only displays, apart from the handler's sign-off.

### Claim states

The spec names four states. In the API they are:

| State | Label on screen | Set when |
|---|---|---|
| `waiting` | Waiting | Seeded (the data's `open`) |
| `in_progress` | In progress | The agent starts on the claim |
| `awaiting_sign_off` | Waiting for sign-off | The agent approves a payout over $1,000 |
| `decided` | Decided | The agent declines or refers, or approves $1,000 or less, or a handler signs off |

A referral counts as decided: the agent's decision is "refer", and the claim leaves the agent's queue for a handler. Payment is tracked apart from the state, so a decided approval shows whether it has been paid.

### The payment rule

Deciding and paying are two operations, as the tech stack asks. `pay_claim` takes the amount and the backend refuses it unless:

- the claim has an approve decision and has not been paid,
- the amount equals the approved payout, and
- the payout is $1,000 or less (the limit comes from `data/company.json`), or a handler has signed off.

When the agent tries to pay a claim over the limit, it gets a 403 explaining that the payment needs a handler's sign-off. When a handler signs off on the dashboard, the backend makes the payment of the approved payout and the claim becomes decided.

### Data

SQLite through Python's built-in `sqlite3`, with no ORM. The backend seeds the database from `data/` on startup when it is empty, and `uv run -m backend.seed` rebuilds it from scratch. The path is `UNDERCOVER_DB`, defaulting to `undercover.db` at the repo root (already ignored by git through `*.db`).

Claims, policies, customers, plans and handlers are nested records, so each table keeps its id and the columns we filter on (such as a claim's `status` and queue `position`) and holds the rest of the record as JSON. The pilot's own records, which are decisions, payments and agent steps, are ordinary columns. The policy wording is read from `data/policy_wording.md` and the agent's instructions from `backend/instructions.md`.

The seed reads only the files it names: `company.json`, `plans.json`, `policies.json`, `customers.json`, `handlers.json` and `claims.json`. It never reads `data/evals/`, `data/security/` or `data/knowledge.json`, and a test checks that no code in `backend/` or `agent/` refers to `evals`. Queue order is the order of `claims.json` (CLM-1001 to CLM-1025).

### The API

Every operation has an `operation_id`, a one-line docstring, Pydantic request and response models and no optional inputs.

| Operation | Route | Used by |
|---|---|---|
| `health` | `GET /api/health` | dashboard |
| `list_claims` | `GET /api/claims` | dashboard, agent runner |
| `get_claim` | `GET /api/claims/{claim_id}` | dashboard, agent |
| `get_policy` | `GET /api/policies/{policy_id}` | dashboard, agent |
| `get_claim_history` | `GET /api/customers/{customer_id}/claim-history` | dashboard, agent |
| `list_handlers` | `GET /api/handlers` | dashboard |
| `get_instructions` | `GET /api/instructions` | dashboard, agent runner |
| `get_policy_wording` | `GET /api/policy-wording` | dashboard, agent runner |
| `start_claim` | `POST /api/claims/{claim_id}/start` | agent runner |
| `add_step` | `POST /api/claims/{claim_id}/steps` | agent runner |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | dashboard |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | agent |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | agent |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | dashboard |

`get_policy` returns the policy with its plan's limits and the details of its add-ons, so the agent gets everything it needs about cover in one call. `get_claim_history` returns only the customer's earlier claims. The agent never sees the customer's contact details, date of birth or address, because it doesn't need them. `get_claim` adds the customer's name, the decision and the payment to the claim.

### The agent

`create_agent` on OpenRouter, keeping the skeleton's `model()` (`openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`). Its tools wrap the API, one each: `get_claim`, `get_policy`, `get_claim_history`, `decide_claim` and `pay_claim`. When the backend refuses a call, the tool returns the refusal to the model as text, so the agent can see, for example, that a payment is waiting for sign-off.

`run(claim_id, thread_id)` is the one entry point. It:

1. calls `start_claim`, which moves the claim to in progress and clears the steps of any earlier run. It refuses claims that are waiting for sign-off or decided, so a claim is never worked twice.
2. builds the system prompt from `get_instructions` and `get_policy_wording`. The wording is 7.7 KB, so it goes in the prompt. This saves the model a tool call on every claim.
3. streams the agent and records every tool call, tool result and model message as a step with `add_step`. The runner records the steps, not the model, so the log is complete even when the model forgets to report.

The instructions in `backend/instructions.md` tell the agent to read the claim, the policy and the history, check the claim against the wording, record a decision (approve, decline or refer, the payout, two or three sentences of reasons and the policy section), and pay when it approves. They tell it to work from the wording alone, as the spec asks.

`uv run -m agent` works every waiting claim in queue order. `uv run -m agent CLM-1001` works one claim. Each prints a line per claim with its decision, payout and state. A run that ends without a decision leaves the claim in progress, and `uv run -m agent CLM-…` can run it again.

### The dashboard

Three views with hash routing (`#/`, `#/claims/CLM-1001`, `#/instructions`), which saves adding a router dependency for three pages:

- **Queue**: a tile with the count for each state, then a table in queue order showing the claim id, customer, type, submitted date, amount claimed, state, decision and payout. It refreshes every 3 seconds, so the team sees the agent move through the queue.
- **Claim**: the story, the items, the documents, the policy and the claim history, then the decision with its reasons and policy section, the payment, and the agent's steps. While the claim is waiting or in progress it refreshes every second, and every 3 seconds after that. When the claim is waiting for sign-off, a handler picks their name and signs off.
- **Instructions**: the agent's instructions and the policy wording, read only.

The data fetching sits in a typed `api.ts`, with TypeScript types that mirror the API's models. It follows the brand: Instrument Sans, with JetBrains Mono for ids and amounts, and light and dark modes from the system setting. State colors are Cerulean for waiting, Marigold for in progress, Coral for waiting for sign-off and Sea Green for decided. Outcome colors are Sea Green for approve, Marigold for refer and Coral for decline. Marigold and Sea Green are darkened for text on light backgrounds. Money is shown as $1,250.00.

### Tests

- Backend: pytest with `TestClient` against a fresh database in a temp folder for each test.
- Agent: the skeleton's stub model, which plays scripted tool calls against the real backend app in a `TestClient`. No test calls a model.
- Dashboard: vitest with a stubbed `fetch`.
- End to end: Playwright runs its own backend on port 8001 with a freshly seeded `e2e` database and Vite on port 5174, so it never touches the dev database or a running `npm run dev`. To stand in for the agent, tests drive the API with Playwright's `request` (start, add steps, decide, pay), so no model is involved. Each test uses its own claims, so tests can run in parallel.

### Not in the pilot

As the spec says, these are out of scope: the claims manual, sign-in, real payments and messages to customers. Scoring the agent against `data/evals/` is also out, because the briefs bring evaluations in later. So are anything from later briefs (a harness, durable state or a checkpointer) and a button on the dashboard that starts the agent. The spec asks the dashboard to show the work, and the agent runs from the command line.

## Phase 1: The backend's data and read operations

Build `backend/db.py` (the connection, schema and seed), `backend/seed.py` (`uv run -m backend.seed`), `backend/models.py` (Pydantic models) and the read routes: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `list_handlers`, `get_instructions` and `get_policy_wording`. Write a first draft of `backend/instructions.md`.

- [x] `uv run -m backend.seed` creates `undercover.db` and prints the counts: 25 claims, 50 policies, 49 customers, 3 plans and 3 handlers
- [x] `GET /api/claims` returns 25 claims in order from CLM-1001 to CLM-1025, all `waiting`
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents, the customer name Maya Patel, and no decision or payment
- [x] `GET /api/policies/POL-2001` returns the Premium plan with its limits (such as a $50 deductible and a $300 per-item limit) and its add-ons
- [x] `GET /api/customers/CUS-3001/claim-history` returns CLM-0412 and no email, phone, address or date of birth
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] `GET /api/instructions` and `GET /api/policy-wording` return the text of `backend/instructions.md` and `data/policy_wording.md`
- [x] The backend seeds an empty database on startup and leaves an existing one alone
- [x] A test checks that no file in `backend/` or `agent/` mentions `evals`, and that the seeded queue has no CLM-1901
- [x] Every route in the OpenAPI schema has an `operation_id`, a one-line description from its docstring and no optional inputs (checked by a test)
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 2: The backend's workflow and the payment rule

Add `start_claim`, `add_step`, `list_steps`, `decide_claim`, `pay_claim` and `sign_off_claim`, with the state changes and the payment rule above.

- [x] `start_claim` moves a waiting claim to `in_progress` and clears its steps. It also works on a claim already in progress, and returns 409 for one waiting for sign-off or decided
- [x] `add_step` and `list_steps` record and return steps in order, each with a kind (`tool_call`, `tool_result` or `message`), its text and a timestamp
- [x] `decide_claim` returns 409 unless the claim is in progress. It returns 422 for an outcome other than approve, decline or refer, for a negative payout, or for a non-zero payout on a decline or refer
- [x] Declining or referring moves the claim to `decided`. Approving $1,000 or less moves it to `decided`, unpaid. Approving more than $1,000 moves it to `awaiting_sign_off`
- [x] `pay_claim` pays an approved claim of $1,000 or less when the amount matches the payout
- [x] `pay_claim` returns 409 with no approve decision, 409 when the claim is already paid, and 422 when the amount doesn't match the payout
- [x] `pay_claim` on an approved payout of $1,000.01 or more returns 403 with "needs a handler's sign-off" before sign-off, and the claim stays unpaid and waiting for sign-off
- [x] `sign_off_claim` with HND-01 on a claim waiting for sign-off records the handler, pays the approved payout and moves the claim to `decided`. It returns 409 for a claim in any other state and 404 for an unknown handler
- [x] After sign-off, a second `pay_claim` returns 409 (already paid)
- [x] `get_claim` shows the decision and the payment, with who signed off and when
- [x] Manual check: with `npm run dev:backend` running, a sequence of `curl` calls on CLM-1002 (start, approve $1,100, pay, sign off) gives 200, 200, 403, 200, and `GET /api/claims/CLM-1002` shows it decided and paid. Then `uv run -m backend.seed` resets it
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 3: The UnderCover Agent

Rewrite `agent/main.py` (the model, the tools and `run`) and add `agent/__main__.py` (the command line). Finish `backend/instructions.md`.

- [x] The agent's tools are `get_claim`, `get_policy`, `get_claim_history`, `decide_claim` and `pay_claim`, and each one only calls the backend's API
- [x] A stub model test runs a full claim (read the claim, the policy and the history, decide approve, pay). The claim ends decided and paid, and the steps hold every tool call, result and message in order
- [x] A stub model test approves a claim over $1,000 and then tries to pay it. The tool returns the backend's refusal, the claim ends waiting for sign-off and unpaid, and the refusal is in the steps
- [x] A stub model test shows the system prompt is built from the backend's instructions and policy wording
- [x] A test shows `run` refuses a claim that is already decided, without calling the model
- [x] Command line tests: `python -m agent CLM-1001` works one claim, and no argument works only the waiting claims, in queue order (stub model)
- [x] `test_model_name` still passes: GPT-6 Luna with low reasoning by default, `MODEL_NAME` when it is set
- [x] Live check (one model call chain, a few cents): with the backend running, `uv run -m agent CLM-1001` prints a decision with a payout and reasons. `GET /api/claims/CLM-1001` shows the decision with a policy section, and `GET /api/claims/CLM-1001/steps` shows the steps. (Run with `MODEL_NAME=openrouter/free`: GPT-6 Luna stopped with OpenRouter's 402 for low credits after recording the decision, before paying)
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 4: The dashboard's layout and queue

Build the app shell (header, navigation for Queue and Instructions, brand fonts and colors, light and dark modes), `api.ts`, hash routing and the queue view.

- [x] Vitest: the queue renders 4 state tiles with the right counts, and a row per claim with its id, customer, type, date, amount, state, decision and payout
- [x] Vitest: amounts are formatted like $1,150.00, and state labels read Waiting, In progress, Waiting for sign-off and Decided
- [x] Vitest: the queue fetches again on its 3-second interval (fake timers), and clicking a row (its claim link, stretched across the row) goes to `#/claims/<id>`
- [x] Vitest: the instructions page shows the agent's instructions and the policy wording
- [x] Playwright MCP: with `npm run dev`, `http://localhost:5173/` shows 25 claims and a Waiting tile of 25. A screenshot in light mode and one in dark mode (`browser_emulate_media`) show the brand fonts and colors, rounded panels with no outlines, and no top-edge lines
- [x] Playwright MCP: after `uv run -m agent CLM-1001` from Phase 3, the queue shows CLM-1001's state and decision without a reload
- [x] `npm run check:ts` passes: Prettier, ESLint, tsc in strict mode with no `any`, and vitest with coverage of 80% or more

## Phase 5: The claim view, live steps and sign-off

Build the claim view: the claim in full, the policy and the history, the decision and payment, the agent's steps with live refresh, and the sign-off control.

- [x] Vitest: the claim view shows the story, items, documents, policy, history, decision, reasons, policy section and payment
- [x] Vitest: a claim waiting or in progress refreshes its steps every second, and a decided claim or one waiting for sign-off slows to every 3 seconds (it keeps refreshing so the agent's last message, sent after the decision, still arrives)
- [x] Vitest: a claim waiting for sign-off shows a handler picker and a Sign off button. Signing off posts the handler id and shows the claim as decided and paid
- [x] Vitest: a claim with no decision says so, and an unknown claim shows "Claim not found"
- [x] Playwright MCP: run `uv run -m agent` on one claim, such as CLM-1002, while `#/claims/CLM-1002` is open, and watch the steps appear one by one before the decision shows
- [x] Playwright MCP: on a claim waiting for sign-off (set up through the API if the agent hasn't produced one), choosing Dana Whitfield and signing off shows the claim paid, and the queue shows it as decided
- [x] Playwright MCP: light and dark screenshots of the claim view are readable, with ids and amounts in JetBrains Mono
- [x] `npm run check:ts` passes with coverage of 80% or more

## Phase 6: End-to-end tests and the full queue

Update the Playwright config to use its own servers and database, replace the health test with tests of the product, update `docs/STATUS.md`, and run the agent over the whole queue.

- [x] `playwright.config.ts` starts a freshly seeded backend on port 8001 with `UNDERCOVER_DB` set to an e2e database, and Vite on port 5174 proxying to it. Both work on Windows
- [x] E2E: the queue shows 25 claims and the state tiles
- [x] E2E: a claim driven through the API (start, steps, decline) shows its steps, the decision and its reasons on the claim view
- [x] E2E: a claim approved over $1,000, with a pay attempt refused through the API, shows Waiting for sign-off. Signing off in the browser shows it paid and decided
- [x] E2E: the instructions page shows the instructions and the policy wording
- [x] `npm run e2e` passes while `npm run dev` is also running, and leaves `undercover.db` unchanged
- [ ] Not run: OpenRouter returned 402 for low credits on GPT-6 Luna, and the free model's daily allowance is too small for 25 claims. Live run (25 claims, well under a dollar on GPT-6 Luna): after `uv run -m backend.seed`, `uv run -m agent` works all 25 claims in order. Each one ends decided or waiting for sign-off, with reasons and a policy section, and no claim over $1,000 is paid without sign-off
- [x] `docs/STATUS.md` describes what is built and lists the commands: `npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check` and `npm run e2e`
- [x] `npm run check` passes in full
