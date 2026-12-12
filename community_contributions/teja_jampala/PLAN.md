# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds UnderCover's claims, the UnderCover Agent that decides them through the backend's API, and a dashboard where the handlers watch the queue, read each decision, follow the agent step by step, read its instructions and sign off large payouts.

## The shape of the build

```
data/ (not evals/) --seed--> SQLite <--> FastAPI backend <--> dashboard (React)
                                              ^
                                              | HTTP only
                                      UnderCover Agent (CLI)
```

- **The backend is the system of record and enforces the rules.** The $1,000 sign-off rule lives in the backend's pay operation, not in the agent's instructions, so the payment is blocked even if the agent tries to pay.
- **The agent sees only the API.** It fetches its instructions, the claim, the policy, the customer's history and the policy wording through the backend. The backend never loads `data/evals/`, so the agent has no route to the answer key.
- **The dashboard reads the same API.** It polls every two seconds, which is enough for watching an agent work and keeps the build simple: no websockets or server-sent events.

## Key decisions

| Decision | Choice | Why |
|---|---|---|
| Database access | Python's built-in `sqlite3`, one connection per request | No new dependency, and the data is small. Nested records (stories, items, documents, trips) go in JSON columns, the way they arrive in `data/` |
| Database file | `backend/undercover.db` by default, or the path in `UNDERCOVER_DB` | Tests and the end-to-end run each get a database of their own. `*.db` is already in `.gitignore` |
| Seeding | The backend seeds an empty database from `data/` on startup, and `uv run -m backend.seed` rebuilds it from scratch | You can reset the queue and run the agent again from a clean start |
| Approval limit | Read from `data/company.json` (`payout_approval_limit`) | The business owns that figure, so it isn't hard-coded |
| Instructions | `backend/instructions.md`, served read only by `GET /api/instructions` | The tech stack says the agent reaches its instructions only through the API, and the dashboard shows the same text |
| Policy wording | `data/policy_wording.md` (the full version) | The spec says decisions follow the policy wording, and the data README says it fits in a prompt |
| Step recording | `run()` streams the agent and posts each step to the backend | The model can't skip or fake the record of its work, and the backend stays free of LangChain |
| Tool errors | The agent's tools return the backend's response text, including errors | When a decision is invalid or a payment is blocked, the model reads why and can correct itself, with no exception handling in the tools |
| Dashboard routing | Hash routes (`#/`, `#/claims/CLM-1001`, `#/instructions`) with a small hook | Three pages don't need a router library |
| End-to-end isolation | Playwright starts its own backend (port 8100, fresh database) and dashboard (port 5174) | The tests change claims, such as signing them off, so they can't share a database with `npm run dev` |

### Claim states

Each claim moves through the states on the spec's list. The seed data's `open` becomes `waiting`.

```
waiting --start--> in_progress --decide (decline or refer)--------------------> decided
                               --decide (approve, payout <= $1,000) --pay----> decided
                               --decide (approve, payout >  $1,000)--> awaiting_signoff --sign off--> decided (paid)
```

- `decide` records the decision once: `approve`, `decline` or `refer`, the payout, the reason (two or three sentences) and the policy section. An approval needs a payout above $0. A decline or referral needs a payout of $0.
- `pay` takes the amount, as the tech stack asks. It's refused unless the claim is approved, the amount matches the approved payout, the claim isn't already paid, and the payout is within the limit or a handler has signed it off.
- `sign off` takes a handler id, checks that the handler may approve over the limit, and records the sign-off. The backend then makes the payment itself, so the payment waits until a handler signs off.
- An approval within the limit counts as decided once the decision is recorded. The payment shows separately as paid or not paid.

### The API

Every operation has an `operation_id`, a one-line docstring and only required inputs.

| Method and path | `operation_id` | Used by |
|---|---|---|
| `GET /api/health` | `health` | dashboard, tests |
| `GET /api/claims` | `list_claims` | dashboard, CLI |
| `GET /api/claims/{claim_id}` | `get_claim` | agent, dashboard |
| `GET /api/policies/{policy_id}` | `get_policy` | agent, dashboard. Includes the plan's limits and the add-ons' details |
| `GET /api/customers/{customer_id}` | `get_customer` | agent, dashboard. Includes the claim history |
| `GET /api/policy-wording` | `get_policy_wording` | agent |
| `GET /api/instructions` | `get_instructions` | agent, dashboard |
| `GET /api/handlers` | `list_handlers` | dashboard |
| `POST /api/claims/{claim_id}/start` | `start_claim` | agent harness |
| `POST /api/claims/{claim_id}/steps` | `record_step` | agent harness |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | dashboard |
| `POST /api/claims/{claim_id}/decision` | `decide_claim` | agent |
| `POST /api/claims/{claim_id}/pay` | `pay_claim` | agent |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | dashboard |

The queue is in the order of `data/claims.json`, which is claim id order.

## Not in this build

These follow the spec's "Not for now" list, or belong to later days:

- The claims manual, and `data/knowledge.json`: the agent works from the policy wording alone.
- Sign-in: a handler picks their name from a list to sign off.
- Real payments, and messages to customers.
- A button to run the agent from the dashboard: the pilot's agent runs from the command line.
- Middleware, retries and other harness work, which is Week 1 Day 5.

---

## Phase 1: The backend's records

Builds the SQLite database, seeded from `data/`, and the read operations for the queue, claims, policies, customers, handlers and the policy wording.

**Why first:** everything else reads these records. Getting the data model and seeding right first means the agent and the dashboard build on something real.

- `backend/db.py`: connects to the database at `UNDERCOVER_DB` or `backend/undercover.db`, creates the tables (claims, policies, customers, plans, add-ons, handlers, decisions, payments, steps) and seeds them from `claims.json`, `policies.json`, `customers.json`, `plans.json`, `handlers.json` and `company.json`. It reads nothing under `data/evals/`.
- `backend/seed.py`: `uv run -m backend.seed` deletes the database and seeds it again.
- `backend/main.py`: the read routes in the API table, apart from `get_instructions` (Phase 3) and `list_steps` (Phase 2).
- `backend/tests/`: a fixture that gives each test a fresh seeded database in a temporary folder.

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for every read route
- [x] A test confirms seeding reads only files directly in `data/`, never under `data/evals/`
- [x] `GET /api/claims` returns 25 claims in order from CLM-1001 to CLM-1025, each with `status` `waiting`, the customer's name, the claim type, the amount claimed and a null decision
- [x] `GET /api/claims/CLM-1001` returns the full claim: story, items, documents, `status` `waiting` and no decision
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] `GET /api/policies/POL-2001` returns the policy with the Premium plan's limits (such as `trip_delay_max` 800.0) and the details of any add-ons
- [x] `GET /api/customers/CUS-3001` returns Maya Patel with her earlier claim CLM-0412
- [x] `GET /api/policy-wording` returns the text of `data/policy_wording.md`
- [x] `GET /api/handlers` returns the three handlers
- [x] `uv run -m backend.seed` rebuilds the database, and a running backend then shows all 25 claims as waiting
- [x] The OpenAPI schema at `/openapi.json` shows an `operation_id` and a one-line summary for every route
- [x] `npm run check:python` passes (ruff, pyright, pytest with at least 80% coverage)

## Phase 2: Decisions, payments and sign-off

Builds the write operations: starting a claim, recording the agent's steps, recording a decision, paying, and a handler's sign-off. Enforces the $1,000 rule.

**Why here:** the rules belong to the backend and can be tested without a model. Once they hold, nothing the agent does can break them.

- `backend/main.py`: `start_claim`, `record_step`, `list_steps`, `decide_claim`, `pay_claim` and `sign_off_claim`, with Pydantic models for the inputs. `decision` is one of `approve`, `decline` or `refer`. A step has a `kind` (`tool_call`, `tool_result` or `message`) and its `content`.
- `get_claim` and `list_claims` now include the decision, the payment and the sign-off.
- Errors use plain messages that a model can act on, such as "Payouts over $1,000.00 wait for a handler's sign-off."

Success criteria:

- [x] `uv run pytest backend -q` passes, with a test for every rule below
- [x] `start_claim` moves a waiting claim to `in_progress`. Starting it again while in progress is allowed, so a stopped run can be repeated. Starting a decided claim returns 409
- [x] `record_step` stores steps, and `list_steps` returns them in order with timestamps
- [x] Deciding a claim that isn't in progress returns 409, and deciding it twice returns 409
- [x] Approving with a $0 payout, or declining or referring with a payout above $0, returns 422
- [x] Declining or referring moves the claim to `decided`
- [x] Approving with a payout of $1,000.00 or less moves the claim to `decided`. `pay_claim` with that amount records the payment, and paying again returns 409
- [x] `pay_claim` with an amount that differs from the approved payout returns 409, and paying a declined claim returns 409
- [x] Approving with a payout of $1,250.00 moves the claim to `awaiting_signoff`, and `pay_claim` for $1,250.00 returns 403 with the sign-off message. No payment is recorded
- [x] `sign_off_claim` with HND-01 records the sign-off, records a payment of $1,250.00 and moves the claim to `decided`. Signing off an unknown handler returns 404, and signing off a claim that isn't awaiting sign-off returns 409
- [x] `npm run check:python` passes

## Phase 3: The UnderCover Agent

Builds the agent from the skeleton: tools that call the API, instructions from the backend, a recorded step for each thing it does, and the command line.

**Why here:** the backend's API and rules are in place, so the agent is a thin layer over them, and its tests can run against the real backend through `TestClient` with a stub model.

- `agent/main.py`:
  - Tools, each a thin call to one API operation: `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `decide_claim(claim_id, decision, payout, reason, policy_section)` and `pay_claim(claim_id, amount)`. They return the backend's response text, errors included.
  - `run(claim_id, thread_id, llm=None)`: starts the claim, fetches the instructions from `GET /api/instructions`, streams the agent, records each tool call, tool result and message as a step, and returns the final reply. The model is GPT-6 Luna at low reasoning effort, or `MODEL_NAME`, as the skeleton already does.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. Each prints the claim id, the decision and the payout.
- `backend/main.py`: `get_instructions`, which serves `backend/instructions.md` read only.
- `backend/instructions.md`: the agent's instructions. Read the claim, the policy, the customer's claim history and the policy wording. Decide by the policy wording alone. Work out the payout as section 10 describes. Refer a claim when it needs a person's judgment or a missing document. Record the decision with a reason of two or three sentences and the policy section it rests on, then pay an approved claim. Payments over $1,000 wait for a handler's sign-off.

Success criteria:

- [x] `uv run pytest agent -q` passes. Every test uses a stub model and calls no real model
- [x] A stub-model test runs CLM-1001 from start to finish: the tools read the claim, policy, customer and wording, then decide an approval of $420.00 and pay it. The claim ends `decided` and paid, and its steps hold each tool call, tool result and the final message
- [x] A stub-model test approves a claim for over $1,000 and then tries to pay: the pay tool returns the sign-off message, the claim ends `awaiting_signoff` and no payment exists
- [x] `GET /api/instructions` returns the text of `backend/instructions.md`, and a test confirms `run` takes its system prompt from it
- [x] A test of the command line with `run` stubbed confirms that `uv run -m agent` works only waiting claims, in queue order, and that `uv run -m agent CLM-1001` works just that claim
- [x] A search confirms nothing in `agent/` or `backend/` (tests aside) refers to `data/evals`
- [x] `npm run check:python` passes

## Phase 4: The dashboard's queue and instructions

Builds the dashboard's look and its first two pages: the queue and the agent's instructions. Sets the end-to-end tests up to run on servers of their own.

**Why here:** the queue is what the handlers see first, and building the layout and brand on two simple pages settles the look before the larger claim page.

- `dashboard/index.html`: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts.
- `dashboard/src/styles.css`: the brand colors as CSS variables, light and dark mode via `prefers-color-scheme`, and rounded panels with no outline. Status colors: decided in Sea Green, in progress in Marigold, waiting for sign-off in Coral, waiting in Cerulean. Raspberry for alerts. Small text in Sea Green or Marigold is darkened on light backgrounds and lightened on dark ones.
- `dashboard/src/api.ts`: types for the API's responses and a small typed `getJson` and `postJson`.
- `dashboard/src/App.tsx`: the header with the UnderCover name and navigation, and hash routing.
- `dashboard/src/Queue.tsx`: a table of every claim with its id, customer, type, amount claimed, submitted date, status, decision and payout, plus counts for each status. It polls every two seconds. Each row links to the claim.
- `dashboard/src/Instructions.tsx`: the instructions, read only.
- `vite.config.ts`: the proxy's target is `BACKEND_URL` if set, else `http://127.0.0.1:8000`.
- `playwright.config.ts`: Playwright starts a backend on port 8100 with a fresh database (`uv run -m backend.seed`, then uvicorn, with `UNDERCOVER_DB` at `e2e/undercover-e2e.db`) and a dashboard on port 5174 pointed at it.

Success criteria:

- [x] `npm run check:ts` passes: Prettier, ESLint, `tsc` in strict mode with no `any`, and vitest with at least 80% coverage, with fetch stubbed
- [x] Vitest tests cover the queue's rows, status labels, money format ($1,250.00), the status counts and the instructions page
- [x] `npm run e2e` passes, with tests that the queue shows all 25 claims, with CLM-1001 waiting (other e2e tests decide some claims in the same database), that clicking CLM-1001 opens its page, and that the instructions page shows the instructions
- [x] `npm run e2e` passes while `npm run dev` is also running, which shows the two don't share servers or a database
- [x] In the browser: the queue at `http://localhost:5173` shows the brand fonts and colors in light and dark mode, with no one-edge borders or lines across the top (checked with Playwright screenshots, as the Playwright MCP server isn't connected)

## Phase 5: The claim page, live steps and sign-off

Builds the claim page: the claim in full, the agent's decision and reasons, its steps as it works, and the sign-off for payouts over $1,000.

**Why here:** this page brings the backend and agent together, and its sign-off flow is the one place a handler acts in the pilot.

- `dashboard/src/Claim.tsx`:
  - The decision: approve, decline or refer, the payout, the reason and the policy section. The payment shows as paid, not paid or waiting for sign-off.
  - The sign-off panel, shown only while the claim waits for sign-off: pick a handler and press "Sign off and pay".
  - The claim: summary, story, the items claimed, the documents, the policy (plan, add-ons, trip, travelers) and the customer's earlier claims.
  - The agent's steps in order: each tool call with its inputs, each result (long ones folded away) and each message. The page polls every two seconds, so the steps appear while the agent works.

Success criteria:

- [x] `npm run check:ts` passes, with vitest tests for each decision state, the payment states, the sign-off panel (shown only while awaiting sign-off, posting the chosen handler) and the step list
- [x] An e2e test drives a claim through the API the way the agent does (start, record steps, approve for $1,250.00, try to pay and be refused), then checks that the page shows the steps, including the refused payment, and the decision waiting for sign-off. It then signs off as Dana Whitfield and checks the claim shows as decided and paid, and that the queue shows it as decided
- [x] An e2e test declines a claim through the API and checks the page shows the decline with its reason and policy section, and no sign-off panel
- [x] `npm run e2e` passes
- [x] In the browser (Playwright screenshots, as the MCP server isn't connected): a claim's page reads clearly in light and dark mode, and the steps appear one by one while the agent runs in Phase 6

## Phase 6: The pilot from end to end

Runs the real agent against the running product, then finishes the docs.

**Why last:** this is the one check that uses a real model, so it comes once everything else passes on stub models.

- Run the agent with the real model on a few claims while the dashboard is open.
- `docs/STATUS.md`: what's built, how to run it (`npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed`) and the API.

Success criteria:

- [x] With `npm run dev` running, `uv run -m agent CLM-1001` decides CLM-1001 with the real model (GPT-6 Luna, or `MODEL_NAME` if set) and prints the decision and payout
- [x] `uv run -m agent` on one claim from `data/claims.json` with an amount claimed over $1,000 records a decision. If the agent approves over the limit, the payment is refused and the claim waits for sign-off
- [x] In the browser (Playwright screenshots, as the MCP server isn't connected): the agent's steps appeared on the claim page as it worked, the decision shows its reason and policy section, and the queue shows the new statuses
- [x] `uv run -m backend.seed` returns the queue to 25 waiting claims
- [x] `docs/STATUS.md` describes the build and every command
- [x] `npm run check` passes in full: Python, TypeScript and Playwright
