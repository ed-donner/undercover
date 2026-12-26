# Plan: the claims pilot

This plan builds what `docs/SPEC.md` asks for: a backend that holds the claims queue, the UnderCover Agent that works it, and a dashboard where the claims team watches it work. It follows `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/BRAND.md`.

## The approach

**The backend is the single source of truth.** The agent sees claims, policies, the policy wording and its own instructions only through the backend's API, and records its work only through that API. The dashboard reads the same API. Because of this, the backend can enforce the rules itself, so a payout over $1,000 can't be paid without sign-off, whatever the agent does.

**The SQLite database is seeded from `data/`.** On startup the backend creates `backend/undercover.db` (ignored by git) if it doesn't exist and loads the plans, policies, customers, handlers, company settings and the claims queue into it. Each record is kept as its JSON, with the claim's status, decision, payment and steps in their own tables. That keeps the code close to the data and avoids a big schema that the pilot doesn't need. The path comes from the environment variable `DATABASE_PATH`, so tests and the e2e run each use their own database. `uv run -m backend.reset` rebuilds the database from `data/`. The backend never reads `data/evals/` or `data/security/`.

**A claim moves through four states.** In `data/claims.json` every claim is `open`. On loading, that becomes `waiting`.

| Status | Meaning | Gets there by |
|---|---|---|
| `waiting` | In the queue | Seeding |
| `in_progress` | The agent is working on it | `start_claim` |
| `awaiting_sign_off` | Approved with a payout over $1,000, payment held | `decide_claim` |
| `decided` | Approved and paid, declined or referred | `decide_claim`, `pay_claim` or `sign_off_claim` |

An approval of $1,000 or less stays `in_progress` until the agent pays it, then becomes `decided`. A decline or referral becomes `decided` right away. An approval over the limit becomes `awaiting_sign_off`. Only a handler's `sign_off_claim` releases its payment and moves it to `decided`. The limit comes from `payout_approval_limit` in `company.json`.

**The payment rule is enforced in `pay_claim`, not in the agent's instructions.** `pay_claim` takes the amount and refuses with `409` unless the claim has an approve decision, the amount equals the approved payout, and the payout is within the limit or has been signed off. The instructions tell the agent the rule too, but the backend doesn't depend on the agent following it.

**The agent reports each step as it works.** `run(claim_id, thread_id)` streams the agent's progress (`agent.stream`) and posts each step to the backend: each tool call with its arguments, each tool result and the final reply. The dashboard polls a claim's steps every two seconds while it's `in_progress`, which is enough to watch it work without adding websockets.

**The instructions live in the backend.** The system prompt is `backend/instructions.md`, served by `get_instructions`. The agent loads it from the API at the start of each run, and the dashboard shows it read only. The policy wording is served the same way from `data/policy_wording.md`. As the spec says, the claims manual isn't served in the pilot.

### The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | `operation_id` | Purpose |
|---|---|---|
| `GET /api/health` | `health` | Already built |
| `GET /api/claims` | `list_claims` | The queue in order: id, customer name, type, amount claimed, submitted date, status, decision and payout |
| `GET /api/claims/{claim_id}` | `get_claim` | The full claim with its decision, payment and sign-off |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | The agent's steps on the claim, in order |
| `GET /api/policies/{policy_id}` | `get_policy` | The policy, with its plan's limits and the add-ons it holds |
| `GET /api/customers/{customer_id}` | `get_customer` | The customer and their claim history |
| `GET /api/handlers` | `list_handlers` | The handlers, for sign-off |
| `GET /api/policy-wording` | `get_policy_wording` | The policy wording as Markdown |
| `GET /api/instructions` | `get_instructions` | The agent's instructions as Markdown |
| `POST /api/claims/{claim_id}/start` | `start_claim` | `waiting` to `in_progress`, or `409` |
| `POST /api/claims/{claim_id}/steps` | `add_step` | Body `{kind, content}`, where kind is `tool_call`, `tool_result` or `reply` |
| `POST /api/claims/{claim_id}/decision` | `decide_claim` | Body `{decision, payout, reasons, policy_section}`. Allowed only `in_progress` |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | Body `{amount}`, which pays or returns `409` as described above |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | Body `{handler_id}`. Allowed only `awaiting_sign_off`. It releases the payment |

`decision` is `approve`, `decline` or `refer`. `payout` is in US dollars and is 0 unless the decision is approve. `policy_section` names the relevant section of the wording, such as "3. Trip Delay".

### The agent's tools

`get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `decide_claim` and `pay_claim`. Each is a thin wrapper around one API call that returns the response, or the error message on `409`, so the agent can see the backend's refusal. `run()` itself calls `start_claim` and `get_instructions` before the agent starts. The tools have no way of reaching anything outside the API.

### The dashboard

There are three views, switched with the URL hash (`#/`, `#/claims/CLM-1001`, `#/instructions`). That keeps it to plain React with no router dependency.

- **Queue**: every claim in queue order with a status chip, decision and payout. The status colors are Sea Green for decided, Marigold for in progress, Coral for awaiting sign-off and Cerulean for waiting. Counts by status sit at the top.
- **Claim**: the story, items, documents and policy summary; the decision with its reasons, policy section and payout; payment status; the agent's activity, updating live; and, when the claim is awaiting sign-off, a sign-off control with a handler picker.
- **Instructions**: the agent's instructions, read only.

It follows `docs/BRAND.md`: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts, rounded panels with no outlines, and light and dark mode from `prefers-color-scheme`. Money is shown as $1,250.00.

The spec doesn't list the sign-off control among the screens. I've added it because the rule says payment waits for a handler's sign-off, and the handlers need somewhere to give it. There's no sign-in, so the handler picks their name.

---

## Phase 1: The backend's data and read operations

Build the database, the seeding and every read operation, so the queue and its records can be served.

- `backend/db.py`: connection, schema, seeding from `data/`, and `reset`
- `backend/main.py`: the `GET` operations from the table above
- `backend/reset.py`: `uv run -m backend.reset`
- `backend/instructions.md`: a first version of the agent's instructions
- `.gitignore`: `backend/undercover.db`
- Tests against a temporary database

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for every read operation and for seeding
- [x] With the backend running, `GET /api/claims` returns 25 claims in the order of `data/claims.json`, the first `CLM-1001`, all `waiting`
- [x] `GET /api/claims/CLM-1001` returns the story, the 3 items, the 4 documents and status `waiting`
- [x] `GET /api/policies/POL-2001` returns plan `premium` with its limits, including `deductible` 50.0
- [x] `GET /api/customers/CUS-3001` returns Maya Patel with 1 earlier claim
- [x] `GET /api/claims/CLM-9999` returns `404`
- [x] `GET /api/policy-wording` and `GET /api/instructions` return Markdown
- [x] `/openapi.json` shows an `operation_id` and a one-line summary on every operation, and no optional inputs
- [x] `uv run -m backend.reset` rebuilds the database and prints the number of claims loaded
- [x] A test confirms that no file in `backend/` or `agent/` refers to `data/evals`
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 2: The backend's workflow and the payment rule

Build the operations that change a claim, and enforce the $1,000 rule in the backend.

- `start_claim`, `add_step`, `decide_claim`, `pay_claim` and `sign_off_claim`, with the transitions in the state table
- Payments and sign-offs recorded with who and when
- Tests for each transition and each refusal

Success criteria:

- [x] `uv run pytest backend -q` passes
- [x] `start_claim` on a waiting claim returns `in_progress`, and a second call returns `409`
- [x] A decline with payout 0 moves the claim to `decided`. So does a referral
- [x] An approval of $420.00, then `pay_claim` with 420.00, moves the claim to `decided` with the payment recorded
- [x] `pay_claim` with an amount that differs from the approved payout returns `409`
- [x] An approval of $1,500.00 moves the claim to `awaiting_sign_off`, and `pay_claim` with 1500.00 returns `409` with a message that it needs a handler's sign-off. No payment is recorded
- [x] `sign_off_claim` with `HND-01` then moves it to `decided` with the payment recorded and Dana Whitfield as the signer
- [x] `sign_off_claim` with an unknown handler returns `404`, and on a claim not awaiting sign-off returns `409`
- [x] `decide_claim` on a claim that isn't `in_progress` returns `409`, and an unknown decision returns `422`
- [x] Steps posted with `add_step` come back in order from `list_steps`
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 3: The UnderCover Agent

Replace the hello-world agent with the claims agent and its command line.

- `agent/main.py`: the tools, `run(claim_id, thread_id)` that starts the claim, loads its instructions from the API, streams the agent and posts each step
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one. Each run prints the claim, decision, payout and status
- `backend/instructions.md`: the full instructions. They cover reading the claim, policy, history and wording; working out the payout from the plan's limits and deductible; giving a decision with two or three sentences of reasons and the policy section; and paying only after an approval, with a payout over $1,000 left for sign-off
- Tests with a stub model, run against the backend through `TestClient`

Success criteria:

- [x] `uv run pytest agent -q` passes, and no test calls a model
- [x] A stub run that approves $420.00 and pays leaves the claim `decided`, with steps recorded for each tool call, each result and the reply
- [x] A stub run that approves $1,500.00 and then tries to pay leaves the claim `awaiting_sign_off` with no payment. The agent's tool result carries the backend's refusal
- [x] A stub run that declines leaves the claim `decided` with payout 0
- [x] The command line with a claim id runs one claim. Without one it runs each waiting claim in queue order (tested with a stub `run`)
- [x] With the backend running and a real model, `uv run -m agent CLM-1001` finishes, prints a decision with a payout and reasons, and the claim is no longer `waiting`. This costs a few cents
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 4: The dashboard's queue and claim views

Build the screens the team reads, in the brand.

- `dashboard/src/api.ts`: typed fetch functions and types for the API
- `dashboard/src/App.tsx`: hash routing, layout and header
- `dashboard/src/Queue.tsx`: the queue with status chips and counts
- `dashboard/src/Claim.tsx`: the full claim, the decision, its reasons and section, and payment
- `dashboard/src/styles.css` and fonts in `index.html`: the brand colors, surfaces and dark mode
- Vitest tests with a mocked `fetch`

Success criteria:

- [x] `npm run check:ts` passes, with strict TypeScript, no `any` and coverage of 80% or more
- [x] In the browser, with Playwright MCP, `http://localhost:5173/` shows 25 claims in queue order with their statuses, and counts by status
- [x] Clicking `CLM-1001` opens its page, which shows the story, items, documents and policy
- [x] For a decided claim, the page shows the decision, payout as $420.00 style, two or three sentences of reasons and the policy section
- [x] The fonts and colors match `docs/BRAND.md` in light mode and in dark mode (checked by screenshot with the color scheme emulated)

## Phase 5: Live activity, sign-off and the instructions view

Build what lets the team watch the agent and act on it.

- `dashboard/src/Activity.tsx`: the agent's steps on a claim, polled every two seconds while it's `in_progress`
- `dashboard/src/SignOff.tsx`: handler picker and sign-off button on a claim awaiting sign-off
- `dashboard/src/Instructions.tsx`: the instructions, read only
- The queue refreshes every few seconds, so status changes appear without a reload
- Vitest tests, including polling with fake timers

Success criteria:

- [x] `npm run check:ts` passes with coverage of 80% or more
- [x] In the browser, running `uv run -m agent CLM-1001` (after a reset) while its page is open shows the steps appear one by one, then the decision, without a reload
- [x] A claim set up through the API as approved at $1,500.00 shows "Awaiting sign-off" and a held payment. Choosing Dana Whitfield and signing off moves it to decided with the payment shown
- [x] `#/instructions` shows the agent's instructions with no way to edit them
- [x] The queue page reflects a status change made through the API within a few seconds

## Phase 6: End-to-end tests, the full queue and the hand-over

Prove the whole thing works together and document it.

- `playwright.config.ts`: the e2e backend runs on its own database, reset before the run
- `e2e/`: tests for the queue, a claim page, sign-off and the instructions page, setting up state through the API, with no model calls
- `docs/STATUS.md`: what's built, and how to run it: `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.reset` and `npm run check`
- A short `README` note only if needed. `docs/STATUS.md` is the main place

Success criteria:

- [x] `npm run e2e` passes
- [x] With a real model, `uv run -m agent` works the whole queue: all 25 claims leave `waiting`, each with a decision, reasons and policy section, and no claim over $1,000 is paid without sign-off (`GET /api/claims` confirms). This costs well under a dollar on the default model, or is free with `MODEL_NAME=openrouter/free`, which may hit its daily allowance. I'll ask before running it
- [x] In the browser, the queue shows the results with the right status colors
- [x] `docs/STATUS.md` lists the commands above, and each one works as written on Windows
- [x] `npm run check` passes in full

## Not in this plan

As the spec says: the claims manual, sign-in, real payments and messages to customers. I'm also not scoring the agent against `data/evals/`. The spec saves that for later, and nothing here opens those files.
