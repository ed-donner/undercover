# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`. It has three parts: a backend that holds UnderCover's records and enforces the rules, the UnderCover Agent that works claims through the backend's API, and a dashboard where handlers watch the queue, read decisions and sign off large payouts. The plan uses six phases, and each one builds on the last.

## The shape of the build

```
data/*.json, policy_wording.md ──seed──▶ SQLite ◀── FastAPI backend (/api/...)
                                                       ▲            ▲
                       UnderCover Agent (tools = API calls)      Dashboard (React)
                       uv run -m agent [CLM-1001]                 queue · claim · instructions
```

- **The backend is the only thing that touches data.** The agent and the dashboard both go through the API, as `docs/TECH_STACK.md` requires. That means the backend can enforce the $1,000 rule whatever the agent does.
- **The seed reads a fixed list of files** from `data/`: `claims.json`, `policies.json`, `customers.json`, `plans.json`, `handlers.json`, `company.json` and `policy_wording.md`. It never reads `data/evals/` or `data/security/`, and a test checks this. The claims manual stays out for now (SPEC: "Not for now").
- **The agent cannot sign off.** It gets no tool for that. Paying is a separate API operation that takes the amount, and the backend refuses any payment over the limit until a handler has signed off.

## Decisions for you to review

These are choices I made where the documents leave room. Change any of them before I implement.

1. **Claim states.** `waiting` → `in_progress` → `awaiting_sign_off` (only an approval over $1,000) → `decided`. A referral is a decision, so a referred claim is `decided` with the outcome "Referred". An approval at or under the limit stays `in_progress` until the agent pays it, so the queue never shows an unpaid approval as decided.
2. **Sign-off pays.** When a handler signs off, the backend records the sign-off and makes the payment of the approved payout in the same step. The agent's earlier payment attempt was refused, and nobody else would retry it. The handler's one action ("Sign off and pay $1,250.00") finishes the claim.
3. **Payments must match the decision.** A payment is refused unless the claim is approved, the amount equals the approved payout and the claim hasn't been paid already. If the amount is over $1,000, it's also refused until a handler signs off. The over-limit check is on the amount itself, so a wrong amount can't slip past the limit.
4. **Less personal data for the agent.** The customer record holds an email, phone, date of birth and address, and the agent doesn't need any of it. The agent reads the customer's **claim history** through `GET /api/customers/{id}/history`, which returns the name, the customer-since date and the previous claims only.
5. **The policy wording is a tool, not part of the prompt.** The agent reads the claim, the policy, the claim history and the wording with four separate tools, and the instructions say to read all four before deciding. That way the step-by-step view shows exactly what the agent read. The policy response also includes the plan's limits as numbers, which makes payouts easier to work out correctly.
6. **The instructions live in `backend/instructions.md`.** The backend serves the file read-only at `GET /api/instructions`, the agent fetches it at the start of each run and the dashboard shows it. A change to the instructions is a reviewed code change.
7. **Storage.** I'll use SQLite through Python's built-in `sqlite3`, with no ORM. Each seed record is kept whole as JSON in a table keyed by its id. Only the fields we filter on or change get their own columns, such as a claim's status and queue position. The records are nested and always read whole, so this is the simplest design that works. The database is `backend/undercover.db`, which is ignored by git and created and seeded on first start. `uv run -m backend.seed` resets it to the seed data. The reset drops and recreates the tables rather than deleting the file, so it also works on Windows while the server is running.
8. **Live steps by polling.** The agent's runner streams the agent's work and posts each step (a tool call, a tool result or the final reply) to the backend. While a claim is in progress, the dashboard polls its steps every 2 seconds. Polling is simpler than websockets or server-sent events and fast enough for this.
9. **The end-to-end tests get their own backend and database** on ports 8001 and 5174, so `npm run check` never changes the claims you are working on. Playwright deletes the test database before each run. The tests set up claims by calling the API the way the agent would, so they never call a model.
10. **Routing.** I'll add `react-router` for three pages with real URLs (`/`, `/claims/CLM-1001`, `/instructions`). It's one well-known dependency instead of a hand-written router.
11. **Live model runs cost money.** The tests never call a model. As a check of the real thing, I'll run the agent on CLM-1001 in Phase 3 and on the whole queue in Phase 6, using `openai/gpt-6-luna`, or `MODEL_NAME` if you've set it. A full queue run is 25 claims and should cost well under $1. Tell me if you'd rather run those yourself or skip them.

Out of scope for the pilot: the claims manual, sign-in, real payments, messages to customers, scoring against `data/evals/`, middleware and the hidden-instruction claim in `data/security/`. Later briefs cover these.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | `operation_id` | Used by | What it does |
|---|---|---|---|
| `GET /api/health` | `health` | checks | Unchanged |
| `GET /api/claims` | `list_claims` | dashboard, CLI | The queue in order: id, type, summary, claimant, submitted date, amount claimed, status, decision, payout |
| `GET /api/claims/{claim_id}` | `get_claim` | agent, dashboard | The claim in full, with its status, decision, sign-off and payment |
| `GET /api/policies/{policy_id}` | `get_policy` | agent, dashboard | The policy, with its plan's limits and add-on details |
| `GET /api/customers/{customer_id}/history` | `get_claim_history` | agent, dashboard | The name, customer-since date and previous claims |
| `GET /api/policy-wording` | `get_policy_wording` | agent | The policy wording, as Markdown |
| `GET /api/instructions` | `get_instructions` | agent, dashboard | The agent's instructions, as Markdown |
| `GET /api/handlers` | `list_handlers` | dashboard | The three handlers, for sign-off |
| `POST /api/claims/{claim_id}/start` | `start_claim` | agent runner | `{thread_id}`: waiting (or a stalled in-progress claim) → in progress |
| `POST /api/claims/{claim_id}/steps` | `add_step` | agent runner | `{thread_id, kind, name, content}`: logs one step |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | dashboard | The steps in order |
| `POST /api/claims/{claim_id}/decision` | `decide_claim` | agent | `{decision, payout, reason, policy_section}`: records the decision |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | agent | `{amount}`: pays, subject to the rules above |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | dashboard | `{handler_id}`: signs off and pays an approval over the limit |

Errors: an unknown id → 404. A bad body → 422, for example a payout other than 0 on a decline or referral. An action in the wrong state → 409, for example deciding a claim that isn't in progress or paying twice. A payment over the limit without sign-off → 403. Amounts are rounded to cents.

---

## Phase 1: Records and the read API

**Builds:** `backend/db.py` (the schema, connection and seed), `backend/seed.py` (`uv run -m backend.seed`), the read operations in the table above, `backend/instructions.md` (a first draft, refined in Phase 3) and `*.db` in `.gitignore`. The backend seeds the database on startup if it's missing. A pytest fixture gives each test a fresh database in a temporary folder.

**Why first:** everything else reads from these records, and the seed is where `data/evals/` is kept out.

Success criteria:

- [x] `uv run -m backend.seed` prints that it loaded 25 claims, 50 policies, 49 customers, 3 plans and 3 handlers
- [x] `GET /api/claims` returns 25 claims, CLM-1001 to CLM-1025 in that order, all `waiting`, each with the claimant's name
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents and `amount_claimed` 420.0, with `decision`, `sign_off` and `payment` all null
- [x] `GET /api/policies/POL-2001` returns plan `premium` with its limits (for example `trip_delay_max` 800.0 and `deductible` 50.0)
- [x] `GET /api/customers/CUS-3001/history` returns Maya Patel's one previous claim (CLM-0412) and no email, phone, date of birth or address
- [x] `GET /api/policy-wording` starts with `# UnderCover Travel Insurance: Policy Wording`, and `GET /api/instructions` returns the instructions
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] A test checks that the seed's file list has nothing under `data/evals/` or `data/security/`, and that CLM-1901 is not in the queue
- [x] A test walks the OpenAPI schema and checks that every operation has an `operation_id` and a docstring summary
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 2: Decisions, payments and the sign-off rule

**Builds:** the write operations: `start_claim`, `add_step`, `list_steps`, `decide_claim`, `pay_claim` and `sign_off_claim`. The tables are `decisions` (the outcome, payout, reason, policy section, thread id, time, and the sign-off handler and time), `payments` (the amount, the time, who signed off) and `steps`. The approval limit comes from the `company.json` seed (`payout_approval_limit`).

**Why now:** the $1,000 rule must hold in the system itself, not depend on the agent behaving. Building it before the agent means the agent is tested against the real guard.

Success criteria (each a pytest test through FastAPI's `TestClient`):

- [x] `start_claim` moves a waiting claim to `in_progress` and logs a start step; starting a decided claim returns 409
- [x] `add_step` then `list_steps` returns the steps in order, with their thread id
- [x] A decline with payout 0 moves the claim to `decided`; a decline with payout 50 returns 422; deciding a waiting claim returns 409
- [x] A referral moves the claim to `decided`, with payout 0
- [x] An approval of $420.00 keeps the claim `in_progress`, a payment of 420.00 then moves it to `decided`, and a second payment returns 409
- [x] A payment that doesn't match the approved payout (420.00 approved, 500.00 paid) returns 409, and a payment on a declined claim returns 409
- [x] **The limit:** an approval of $1,250.00 moves the claim to `awaiting_sign_off`; a payment of 1250.00 then returns 403 and no payment is recorded
- [x] `sign_off_claim` with HND-01 on that claim records the sign-off, pays $1,250.00 and moves the claim to `decided`; `GET /api/claims/{id}` shows the payment as signed off by Dana Whitfield
- [x] Sign-off on a claim that isn't awaiting sign-off returns 409; an unknown handler returns 404
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 3: The UnderCover Agent

**Builds:**

- `agent/main.py`: six tools, each one call to the API: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim` and `pay_claim`. There is no sign-off tool. Every tool returns the backend's answer to the model, refusals included, instead of crashing. A wrong id gets "not found", which the model can correct, and a payment blocked at the limit is something the agent reads and reports. (Changed during the build: the first live run showed the model passing a claim id as a customer id.)
- `run(claim_id, thread_id)`, the one entry point. It fetches the instructions from the API, starts the claim, runs `create_agent` with `agent.stream(...)` and posts each step to the backend as it happens. It returns the final reply. The model is set up as it is now: `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. Each run gets a new thread id and prints one line per claim: the id, the outcome, the payout and the status.
- `backend/instructions.md`, refined. It covers the role; reading the claim, the policy, the claim history and the wording before deciding; checking the trip dates, the exclusions and the required documents; working out the payout with the wording's section 10; referring a claim when it needs judgment or a missing document; writing a reason of two or three sentences with the policy section; and paying an approval, accepting that a payout over $1,000 waits for sign-off.

**Why this way:** a step recorded by the runner, outside the model, can't be skipped or invented by the model. Every read goes through the API, so the agent never touches `data/`.

Success criteria:

- [x] Stub-model tests (no real model), with the agent's HTTP client pointed at the test backend:
  - [x] an approval of $420.00 on CLM-1001: the agent calls the four read tools, decides and pays, and the claim ends `decided` with the payment recorded
  - [x] an approval of $1,250.00: the agent's `pay_claim` gets the 403 message back, the claim ends `awaiting_sign_off` and no payment is recorded
  - [x] a decline: the claim ends `decided`, with the reason and policy section stored
  - [x] a read with a wrong id returns "not found" to the model instead of ending the run
  - [x] every tool call, tool result and the final reply appear in `list_steps` with the run's thread id
  - [x] the CLI with no argument works only the waiting claims, in queue order; with an id, it works that claim
- [x] A test checks that the agent's tools are exactly the six above, with no sign-off tool
- [x] `test_model_name` still passes (the default model and the `MODEL_NAME` override)
- [x] Live, with `npm run dev` running: `uv run -m agent CLM-1001` prints a decision, and `GET /api/claims/CLM-1001` then shows a decision with a reason and a policy section, and the steps the run recorded
- [x] `uv run -m backend.seed` resets CLM-1001 to `waiting`
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 4: The dashboard: layout, queue and instructions

**Builds:**

- The brand: the Google Fonts (Instrument Sans, Instrument Serif, JetBrains Mono) in `index.html`; `styles.css` with the brand colors as CSS variables; light and dark mode through `prefers-color-scheme`; rounded panels with no outlines; Sea Green and Marigold darkened for text in light mode and lightened in dark mode.
- `api.ts`: typed fetch functions and the types for the API's responses. `format.ts`: money as `$1,250.00` and dates.
- The header: "UnderCover" with an Instrument Serif tagline, and links to Queue and Instructions.
- **Queue** (`/`): a count for each state, then a table in queue order: id (in mono), claimant, type, summary, amount claimed, a status badge, and the outcome and payout once decided. Each row links to the claim. The page polls every 3 seconds, so you can watch the agent work through the queue.
- The status badge colors: Waiting in Cerulean, In progress in Marigold, Waiting for sign-off in Coral and Decided in Sea Green. The labels are plain words.
- **Instructions** (`/instructions`): the agent's instructions, read-only, with a note saying they're read-only.
- The end-to-end setup in `playwright.config.ts`: a backend on port 8001 with `UNDERCOVER_DB` pointing to a test database that is deleted at the start of each run, and Vite on 5174 with its `/api` proxy pointed at it. Vite reads the target from the environment and defaults to 8000. The health test is replaced.

Success criteria:

- [x] Vitest: the queue renders rows and state counts from a stubbed API, the badges show the right labels, the money format gives `$1,250.00`, and the instructions page renders the text
- [x] Playwright: the queue shows 25 claims, starting with CLM-1001, all Waiting; clicking CLM-1001 opens `/claims/CLM-1001`; the Instructions page shows the instructions
- [x] Checked with the Playwright MCP server, with screenshots in light and dark mode: brand fonts and colors, rounded panels with no outlines, no one-sided borders and no lines across the top
- [x] `npm run check:ts` passes, with ESLint strict, no `any` and vitest coverage of at least 80%

## Phase 5: The dashboard: the claim page and sign-off

**Builds:**

- **Claim** (`/claims/:id`), in panels:
  - The claim: the story, the items claimed with amounts and the total, and the documents (each one's name, type and text).
  - The policy: the plan, the add-ons, the trip dates and destination, the trip cost and the travelers.
  - The claim history: the earlier claims with their dates, outcomes and amounts paid.
  - The decision: Approved, Declined or Referred, the payout, the reason, the policy section, and the payment state: paid, waiting for sign-off, or none.
  - The agent's steps: a timeline in plain labels ("Read the claim", "Read the policy wording", "Recorded the decision", "Payment refused: needs sign-off"). Each tool's input and result can be expanded. While the claim is in progress, the page polls every 2 seconds.
- **Sign-off**: on a claim waiting for sign-off, a handler picks their name from a list and clicks "Sign off and pay $1,250.00". The page then shows the payment, with who signed it off. Without sign-in, picking a name is the honest version of this for the pilot.

Success criteria:

- [x] Vitest: the claim page renders every panel from a stubbed API; the decision panel covers approve, decline, refer and waiting for sign-off; the sign-off button calls `sign_off_claim` with the chosen handler and then shows the payment
- [x] Playwright, with each test setting up its claim through the API (start, add steps, decide, pay):
  - [x] a claim decided by the "agent" shows its outcome, payout, reason, policy section and steps in order
  - [x] the steps of a claim in progress appear on the page as they're added, without a reload
  - [x] a $1,250.00 approval shows "Waiting for sign-off"; a payment attempt through the API gets 403; signing off as Dana Whitfield in the dashboard pays it, and the claim shows as Decided in the queue
- [x] Checked with the Playwright MCP server: the claim page in light and dark mode, and the sign-off flow from start to finish
- [x] `npm run check:ts` and `npm run e2e` pass

## Phase 6: The pilot end to end

**Builds:** nothing new unless the checks turn something up. This phase runs the real agent over the real queue with the dashboard open, fixes what that shows, and finishes the documentation.

(What the run turned up: OpenRouter limits new accounts to 20 requests a minute for this model, and the first run stopped at CLM-1006 with a 429 error. The model now retries up to 10 times, with the client's backoff, which waits out a one-minute window. The instructions also now tell the agent to read the claim on its own first, because it had been guessing the policy and customer ids.)

Success criteria:

- [x] `uv run -m backend.seed`, then `npm run dev`, then `uv run -m agent` works all 25 claims in queue order and prints a line for each one (this is the live run from decision 11)
- [x] Afterward, every claim is `decided` or `awaiting_sign_off`, none is left `in_progress`, and every decided claim has a reason and a policy section
- [x] No payment over $1,000 is recorded without a sign-off: checked with a query against the database
- [x] Checked with the Playwright MCP server during the run: the queue's statuses change as the agent works, and an open claim's steps appear live
- [x] One claim waiting for sign-off is signed off in the dashboard and shows as paid
- [x] `docs/STATUS.md` describes what's built and lists the commands: `uv sync`, `npm install`, `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed` and `npm run check`
- [x] `npm run check` passes in full: ruff, pyright, pytest ≥80%, Prettier, ESLint, tsc, vitest ≥80% and Playwright
