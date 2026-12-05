# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds UnderCover's records and enforces the payment rule, the UnderCover Agent that decides claims through the backend's API, and a dashboard for the handlers. It follows `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`.

## The approach

**The backend is the system of record and the rule keeper.** Everything the agent reads or does goes through the API, so the $1,000 sign-off rule lives in one place, in the payment operation, where the agent can't get round it. The agent may try to pay; the backend refuses until a handler signs off.

**Claim states.** A claim is `waiting`, `in_progress`, `waiting_for_signoff` or `decided`, the four states the spec names. The seed data marks every claim `open`, which loads as `waiting`.

| Event | From | To |
|---|---|---|
| The agent starts work | `waiting` or `in_progress` | `in_progress` |
| The agent records a decline or a referral | `in_progress` | `decided` |
| The agent approves with a payout of $1,000 or less | `in_progress` | `decided` |
| The agent approves with a payout over $1,000 | `in_progress` | `waiting_for_signoff` |
| A handler signs off, which releases the payment | `waiting_for_signoff` | `decided` |

A claim whose run ends without a decision stays `in_progress` and can be run again.

**Payments.** Paying is its own operation, `pay_claim`, that takes the amount, as the tech stack asks. It succeeds only when the claim is approved, the amount equals the approved payout, it hasn't been paid, and the payout is $1,000 or less. Over the limit, the payment is made by the handler's sign-off, and only a handler whose record says `can_approve_over_limit` may sign off. No money moves; a payment is a row in the database.

**What the agent sees.** Claims, the policy with its plan limits and add-ons, the customer's claim history and the policy wording. For the history, the API returns the customer's name and earlier claims only, not their address, phone or date of birth, because the agent doesn't need them. Nothing in `backend/` or `agent/` reads `data/evals/`, and the claims manual is left out for the pilot.

**The agent's instructions** live in the backend as `backend/instructions.md`, served read-only by the API. The agent fetches them at the start of each run and the dashboard shows the same text, so what handlers read is exactly what the agent works from.

**Step by step.** The agent's entry point `run(claim_id, thread_id)` streams the LangChain agent's updates and posts each one to the backend as a step: a tool call, a tool result or the agent's message. The dashboard polls a claim's steps every two seconds while it's in progress. Polling is simpler than server-sent events and fast enough for a person watching.

**Starting a run.** The dashboard's Run agent button calls `run_agent`, which starts the agent in a FastAPI background task and returns the thread id. `uv run -m agent CLM-1001` runs it from the command line, and `uv run -m agent all` works through every waiting claim in the queue.

**Storage.** SQLite through Python's `sqlite3`, no ORM. The database file comes from `UNDERCOVER_DB`, defaulting to `backend/undercover.db` (git-ignored). The backend seeds an empty database from `data/` on startup, and `uv run -m backend.seed` resets it to the seed data. Lists and nested records (items, documents, add-ons, travelers, earlier claims) are stored as JSON text in their row; the pilot never queries inside them.

**Tests never call a model.** Agent tests use the stub chat model already in `agent/tests/`, with the backend reached through FastAPI's `TestClient`. End-to-end tests play the agent's part by calling the API directly. I check one real run myself in Phase 3 and Phase 6, which costs a few cents on `openai/gpt-6-luna`, or nothing with `MODEL_NAME=openrouter/free`.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | `operation_id` | What it does |
|---|---|---|
| `GET /api/health` | `health` | Check that the backend is running (exists) |
| `GET /api/claims` | `list_claims` | The queue: id, customer name, type, amount claimed, submitted date, status |
| `GET /api/claims/{claim_id}` | `get_claim` | One claim in full, with its decision, sign-off and payment if any |
| `GET /api/policies/{policy_id}` | `get_policy` | A policy with its plan's limits and its add-ons spelled out |
| `GET /api/customers/{customer_id}/history` | `get_claim_history` | The customer's name and earlier claims |
| `GET /api/policy-wording` | `get_policy_wording` | The policy wording as Markdown |
| `GET /api/agent/instructions` | `get_agent_instructions` | The agent's instructions |
| `GET /api/handlers` | `list_handlers` | The claims handlers |
| `POST /api/claims/{claim_id}/start` | `start_claim` | Mark a claim in progress |
| `POST /api/claims/{claim_id}/steps` | `record_step` | Add a step: thread id, kind, title, detail |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | The claim's steps in order |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | Decision, payout, reason, policy section |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | Pay an approved claim the given amount |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off` | A handler signs off and the payment is released |
| `POST /api/claims/{claim_id}/run` | `run_agent` | Start the agent on the claim in the background |

Errors: 404 for an unknown id, 409 for an action the claim's state doesn't allow (with a plain message saying why), 403 for a handler without authority to sign off, 422 for invalid input.

## Phase 1: Records and the read API

Builds the database, the seed and every read operation, so the agent and the dashboard have something to read.

- `backend/db.py`: the schema (claims, policies, customers, plans, add-ons, handlers, decisions, payments, sign-offs, steps) and a connection per request from `UNDERCOVER_DB`.
- `backend/seed.py`: loads `company.json`, `plans.json`, `policies.json`, `customers.json`, `handlers.json` and `claims.json` from `data/`, and nothing else. Runnable as `uv run -m backend.seed`.
- The read routes in the table above, `backend/instructions.md` with a first version of the instructions, and Pydantic response models.

Success criteria:

- [x] `uv run -m backend.seed` prints that it loaded 25 claims, 50 policies, 49 customers, 3 plans and 3 handlers
- [x] `GET /api/claims` returns 25 claims, all `waiting`, sorted by submitted date
- [x] `GET /api/claims/CLM-1001` returns the claim with its 3 items, its documents and `"decision": null`
- [x] `GET /api/policies/POL-2001` returns the Premium plan with a trip delay maximum of 800 and a deductible of 50
- [x] `GET /api/customers/CUS-3001/history` returns Maya Patel and CLM-0412, and no email, phone, address or date of birth
- [x] `GET /api/policy-wording` returns text that starts with `# UnderCover Travel Insurance: Policy Wording`
- [x] `GET /api/agent/instructions` returns the contents of `backend/instructions.md`
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] Every route in `/openapi.json` has an `operation_id` and a summary, and no optional parameters (a pytest test checks this)
- [x] A test confirms the seed reads no file under `data/evals/`, and `rg evals backend agent` finds nothing outside that test
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 2: Decisions, payments and sign-off

Builds the write operations and the rule that blocks payment over $1,000 without sign-off. This is the heart of the pilot's controls, so it comes before the agent and gets the most tests.

- `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off` and `run_agent`, with the state rules from the table in "The approach".
- `record_decision` takes `decision` (`approve`, `decline` or `refer`), `payout`, `reason` and `policy_section`. An approval needs a payout above zero and no more than the amount claimed; a decline or referral needs a payout of zero. It's only accepted while the claim is in progress.
- `run_agent` calls `agent.run` in a background task; tests replace it with a stub.

Success criteria:

- [x] `POST /start` on a waiting claim returns it as `in_progress`; on a decided claim it returns 409
- [x] A step posted to `/steps` comes back from `GET /steps` in order, with its time
- [x] Declining a claim makes it `decided` with payout $0.00
- [x] Approving $420.00 makes the claim `decided`; `pay_claim` with 420.00 records the payment; a second `pay_claim` returns 409
- [x] `pay_claim` with an amount other than the approved payout returns 409
- [x] `pay_claim` on a declined or referred claim returns 409
- [x] Approving $1,250.00 makes the claim `waiting_for_signoff`, and `pay_claim` with 1250.00 returns 409 with a message that the payment waits for a handler's sign-off
- [x] `sign_off` by a handler without `can_approve_over_limit` returns 403; by HND-01 it makes the claim `decided`, records the sign-off and a payment of $1,250.00
- [x] `sign_off` on a claim that isn't waiting for sign-off returns 409
- [x] An approval above the amount claimed, or a decline with a payout, returns 422
- [x] `run_agent` returns a thread id and calls the agent once with the claim id and that thread id (stubbed)
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 3: The UnderCover Agent

Replaces the hello-world agent with one that decides claims. Its tools are thin wrappers over the API, so the backend stays the only way in.

- Tools: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`.
- `backend/instructions.md`, full version: read the claim, the policy, the history and the wording; check the claim against the wording; approve, decline or refer; work out the payout, showing the calculation; record the decision with a two or three sentence reason and the policy section; pay an approval; if the payment waits for sign-off, say so and stop. Refer when the wording leaves it to judgment or information is missing.
- `run(claim_id, thread_id)`: fetches the instructions, calls `start_claim`, streams the agent and posts each update as a step. If the run ends with no decision recorded, it posts a step saying so.
- `agent/__main__.py`: `uv run -m agent CLM-1001` and `uv run -m agent all`.

Success criteria:

- [x] A stub-model test runs a full approval of CLM-1001 for $420.00 through the tools, and the claim ends `decided` with a payment
- [x] A stub-model test approves a claim over $1,000, the agent's `pay_claim` call gets the backend's refusal as its tool result, and the claim ends `waiting_for_signoff` with no payment
- [x] A stub-model test confirms the steps recorded are the tool calls, the tool results and the final message, in order
- [x] A stub-model test confirms a run with no decision leaves the claim `in_progress` and records a step saying so
- [x] The system prompt the agent uses is the text from `GET /api/agent/instructions` (tested)
- [x] The existing model test still passes: `openai/gpt-6-luna` by default, `MODEL_NAME` when set
- [x] With the backend running, `uv run -m agent CLM-1001` makes one real run: the claim gets a decision with a reason, a policy section and steps (checked by me, a few cents of spend)
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 4: The dashboard: queue and instructions

Builds the dashboard's frame in UnderCover's brand, the queue and the instructions page.

- Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts; brand colors as CSS variables; light and dark mode from the system setting.
- A small hash router (`#/`, `#/claims/CLM-1001`, `#/instructions`), about twenty lines, rather than adding a routing library for three pages.
- The queue: a table of claims with id, customer, type, amount claimed, submitted date and status, and a count of claims in each state at the top. Status chips use Sea Green, Marigold, Coral and Cerulean for the four states. Each row links to the claim. It refreshes every five seconds so handlers see claims move.
- The instructions page shows the agent's instructions as read-only text.
- A typed API module (`dashboard/src/api.ts`) with types matching the backend's responses; amounts formatted as `$1,250.00`.

Success criteria:

- [x] Vitest tests with a stubbed `fetch` cover the queue, the state counts, the status chips, the instructions page and money formatting
- [x] `npm run check:ts` passes with coverage of at least 80%, with strict TypeScript and no `any`
- [x] With `npm run dev`, the Playwright MCP server shows the queue at `http://localhost:5173` with 25 claims and 25 waiting
- [x] The Playwright MCP server shows the instructions page with the same text as `backend/instructions.md`, and no way to edit it
- [x] Screenshots in light and dark mode show the brand fonts and colors, rounded panels with no outlines, and no one-edge borders

## Phase 5: The dashboard: a claim in full

Builds the claim page, where handlers see the claim, the agent's work and its decision, and sign off.

- The claim: customer, policy and plan, trip, story, items, documents and amount claimed.
- The decision: approve, decline or refer, the payout, the reason and the policy section, and the payment or sign-off when there is one.
- The agent's steps as a timeline, polled every two seconds while the claim is in progress.
- A Run agent button for waiting and in-progress claims.
- For a claim waiting for sign-off, a sign-off panel: pick a handler and sign off; the backend's 403 message is shown if that handler can't.

Success criteria:

- [x] Vitest tests cover each part of the page in each state, the polling, the Run agent button and both sign-off outcomes
- [x] `npm run check:ts` passes with coverage of at least 80%
- [x] With `npm run dev`, the Playwright MCP server shows CLM-1001 in full: story, 3 items totaling $420.00, documents
- [x] After a real Run agent click on a claim, the Playwright MCP server shows steps appearing while it runs, then the decision with its reason and policy section, and the queue shows the new status
- [x] For a claim the agent approves above $1,000, the Playwright MCP server shows it waiting for sign-off with no payment, then decided and paid after signing off as Dana Whitfield

## Phase 6: End-to-end tests and handover

Puts the whole flow under Playwright tests, isolated from the data a student is working with, and brings the documents up to date.

- Playwright starts its own backend on port 8001 with `UNDERCOVER_DB=e2e/undercover-e2e.db`, deleted before each run, and its own Vite on port 5174. The Vite proxy target comes from an environment variable that defaults to port 8000. This keeps `npm run e2e` from wiping the dev database.
- E2E tests play the agent's part through the API: start a claim, post steps, record a decision, try to pay.
- `docs/STATUS.md` describes what's built and how to run it; a short `README` section in `backend/` and `agent/` only if needed.

Success criteria:

- [x] An e2e test opens the queue and sees 25 claims
- [x] An e2e test approves a claim under $1,000 through the API, and the dashboard shows it decided and paid, with its steps
- [x] An e2e test approves a claim over $1,000, sees the payment refused, signs off in the dashboard and sees it decided and paid
- [x] An e2e test declines a claim and sees the decision and its reason on the claim page
- [x] An e2e test opens the instructions page
- [x] The existing health test is replaced or kept passing
- [x] Running `npm run e2e` leaves `backend/undercover.db` unchanged
- [x] `uv run -m agent all` works through the queue for real, and the dashboard shows every claim decided or waiting for sign-off (checked by me; about 25 runs of spend, or free with `MODEL_NAME=openrouter/free`)
- [x] `docs/STATUS.md` is up to date
- [x] `npm run check` passes in full

## Not in this plan

- Scoring the agent against the handlers' decisions in `data/evals/`. The spec says they're for checking the agent; the evaluations come in a later build, and I won't open that folder unless you ask.
- The claims manual, sign-in, real payments and messages to customers, as the spec says.
- The security claim in `data/security/`.
