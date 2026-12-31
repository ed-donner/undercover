# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds the claims queue and enforces the payout rule, the UnderCover Agent that works the queue, and a dashboard where the claims team follows the agent's work. It follows `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`.

There are six phases. Each one ends with every check passing, its criteria ticked, `docs/STATUS.md` updated and a commit.

## How it fits together

```
data/*.json, policy_wording.md ──seed──> SQLite (backend/undercover.db)
                                              │
                         FastAPI backend (/api/...): owns the claim states and the payout rule
                            ▲                                   ▲
            HTTP only       │                                   │  HTTP, polled
                            │                                   │
   UnderCover Agent (uv run -m agent)                Dashboard (React, Vite)
   create_agent + tools on OpenRouter                queue, claim pages, steps, instructions
```

The backend is the only part that reads `data/`. The agent and the dashboard reach everything through the API.

## Key decisions

These are the choices that shape the build. Each one is worth a look before you approve the plan.

1. **SQLite with the standard library's `sqlite3`, no ORM.** There are eight small tables. Nested data that's only ever read whole (a claim's items and documents, a policy's trip and travelers, a customer's earlier claims) is stored as JSON text in its row. That keeps the schema short and the seed a straight copy of `data/`.

2. **The backend owns the claim's state, and each move is one API operation.** The spec's four states are stored as `waiting`, `in_progress`, `awaiting_sign_off` and `decided`, shown as Waiting, In progress, Waiting for sign-off and Decided.

   | Operation | Who calls it | Allowed when | Result |
   |---|---|---|---|
   | `start_claim` | the agent's entry point | waiting | in progress |
   | `decide_claim` | the agent | in progress | approve over $1,000: waiting for sign-off; anything else: decided |
   | `pay_claim` | the agent | approved and not paid | records the payment, or refuses it (below) |
   | `sign_off_claim` | a handler, in the dashboard | waiting for sign-off | records the sign-off, pays the approved payout, decided |

   Each move is an `UPDATE ... WHERE status = <the state it needs>`, so a claim can't be started or decided twice. A decided claim is final; `uv run -m backend.seed` resets the queue for another run.

3. **The $1,000 rule is enforced by the backend, not by the prompt.** `pay_claim` refuses with 403 when the amount is over the limit (from `data/company.json`) and no handler has signed off. It also refuses any amount other than the approved payout, so the agent can't approve $900 and pay $1,500. The limit is "over $1,000", so exactly $1,000.00 pays straight away. The instructions also tell the agent not to pay over the limit, but the rule holds even when it tries.

4. **The agent only talks HTTP.** Its tools are thin wrappers over API operations: `get_claim`, `get_policy`, `get_customer` (the claim history), `decide_claim` and `pay_claim`. When the backend refuses something, the tool returns the refusal to the model as text instead of crashing the run, so the model sees why. Starting the claim and recording steps are done by the entry point, not by the model, so the model can't skip them.

5. **The instructions come from the backend and include the policy wording.** `backend/instructions.md` holds how to decide a claim. `GET /api/instructions` returns it with `data/policy_wording.md` appended, and the agent uses that text as its system prompt. Two reasons: the agent always has the wording without having to remember to fetch it, and the long part of the prompt is the same for every claim, so the provider can cache it and later claims cost less. The dashboard shows the same text, so the team sees exactly what the agent is told. (The alternative is a `get_policy_wording` tool. It reads well in the steps but costs more and relies on the model calling it.)

6. **The agent's steps are recorded as it works, and the dashboard polls.** `run()` streams the agent with `stream_mode="updates"` and posts every tool call, tool result and message to `POST /api/claims/{id}/steps`. The claim page polls the steps every second while the claim is in progress, and the queue polls every two seconds. Polling is simpler than server-sent events and plenty for three handlers.

7. **The API leaves out customers' contact details.** `get_customer` returns the name, customer since and earlier claims. The email, phone, date of birth and address stay in the database: the agent doesn't need them to decide, the screens don't need them, and the pilot sends no messages.

8. **The handlers' decisions stay out.** The seed reads `claims.json`, `policies.json`, `customers.json` and `handlers.json`, and nothing in `data/evals/` or `data/security/`. A test checks the queue is exactly CLM-1001 to CLM-1025. Scoring the agent against the handlers is for when you ask for it.

9. **The end-to-end tests get their own servers and database.** Playwright starts a freshly seeded backend on port 8010, with its database at `e2e/undercover.db`, and the dashboard on port 5174, so a test run never touches the queue you're working with in `npm run dev`. The tests play the agent's part by calling the API, since tests never call a model. They share that one database, so they run one at a time and each works on its own claim.

10. **New dependency: `react-router`** for the three pages, so each claim has its own URL and the back button works.

### Not in the pilot

As the spec says: the claims manual, sign-in, real payments and messages to customers. Also left for later days: retrying a claim that's stuck in progress after a crash (durable state), a scoreboard against the handlers' decisions (evaluations), a handler sending an approval back to the agent, and checks for hidden instructions in claims.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | `operation_id` | Purpose |
|---|---|---|
| `GET /api/health` | `health` | Already there |
| `GET /api/claims` | `list_claims` | The queue in order, with each claim's state, decision and payout |
| `GET /api/claims/{claim_id}` | `get_claim` | One claim in full, with its decision, sign-off and payment |
| `GET /api/policies/{policy_id}` | `get_policy` | One policy |
| `GET /api/customers/{customer_id}` | `get_customer` | A customer's name and claim history |
| `GET /api/handlers` | `list_handlers` | The handlers, for sign-off |
| `GET /api/instructions` | `get_instructions` | The agent's instructions with the policy wording |
| `POST /api/claims/{claim_id}/start` | `start_claim` | Waiting to in progress |
| `POST /api/claims/{claim_id}/steps` | `add_step` | Record one step of the agent's work |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | The agent's steps, in order |
| `POST /api/claims/{claim_id}/decision` | `decide_claim` | Approve, decline or refer, with payout, reasons and policy section |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | Pay the approved amount, or refuse |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | A handler signs off an approval over $1,000, which pays it |

Refusals use 404 for an unknown id, 409 for the wrong state, 422 for invalid input and 403 for a payment that needs a sign-off. Amounts are US dollars, rounded to cents.

## Phase 1: The database, the seed and the read API

**Builds:**

- `backend/db.py`: the schema and a connection per request. The database is `backend/undercover.db`, or the path in `UNDERCOVER_DB` (used by the tests and the end-to-end servers).
- `backend/seed.py`: `uv run -m backend.seed` drops and rebuilds the database from `data/`, with every claim waiting. The backend also seeds on startup when the database file doesn't exist yet, so `npm run dev` works first time.
- The read operations: `list_claims`, `get_claim`, `get_policy`, `get_customer` and `list_handlers`, with Pydantic response models.

**Why first:** everything else reads from this, and getting the data's shape right in the API settles what the agent and the dashboard work with.

**Success criteria:**

- [x] `uv run -m backend.seed` creates `backend/undercover.db` and prints `Seeded 25 claims, 50 policies, 49 customers and 3 handlers`
- [x] `GET /api/claims` returns 25 claims, CLM-1001 first and CLM-1025 last, every one `waiting` with no decision
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents, `amount_claimed` 420.0, status `waiting`, and `null` decision, sign-off and payment
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] `GET /api/policies/POL-2001` returns the `premium` plan, the Rome trip from 2026-06-10 to 2026-06-18 and a trip cost of 3100.0
- [x] `GET /api/customers/CUS-3001` returns Maya Patel with one earlier claim, CLM-0412, and no email, phone, date of birth or address
- [x] `GET /api/handlers` returns Dana Whitfield, Marcus Oyelaran and Priya Raman
- [x] A pytest checks that the seeded queue is exactly CLM-1001 to CLM-1025
- [x] A pytest walks `/openapi.json` and checks every operation has an `operation_id`, a description and no optional parameters or body fields
- [x] Deleting `backend/undercover.db` and starting the backend recreates it with 25 waiting claims
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 2: The claim workflow and the payout rule

**Builds:** `start_claim`, `add_step`, `list_steps`, `decide_claim`, `pay_claim` and `sign_off_claim`, with the state moves and refusals in the table above. A decline or a referral has a payout of $0. The sign-off checks that the handler exists and can approve over the limit.

**Why now:** the rules the spec insists on live here, and they're easiest to test thoroughly before any model or screen is involved.

**Success criteria** (pytest against a seeded test database, then the same calls with `curl` against a running backend):

- [x] `start_claim` on CLM-1001 returns status `in_progress`; a second `start_claim` returns 409
- [x] `decide_claim` on a claim that's still waiting returns 409
- [x] Two `add_step` calls then `list_steps` return both steps in order; `add_step` on CLM-9999 returns 404
- [x] Approving CLM-1001 for $420.00 makes it `decided`; `pay_claim` for 420.00 records the payment; paying again returns 409
- [x] `pay_claim` for an amount other than the approved payout returns 409 and records nothing
- [x] A decline with a payout above $0 returns 422; a decline with $0 makes the claim `decided`, and `pay_claim` on it returns 409
- [x] A referral makes the claim `decided` with a payout of $0
- [x] Approving CLM-1002 for $1,150.00 makes it `awaiting_sign_off`; `pay_claim` for 1150.00 returns 403 with `A payout over $1,000.00 needs a handler's sign-off.` and records no payment
- [x] Approving for exactly $1,000.00 makes the claim `decided`, and `pay_claim` for 1000.00 succeeds
- [x] `sign_off_claim` on CLM-1002 by HND-01 makes it `decided` with a payment of 1150.00 signed off by Dana Whitfield; `pay_claim` on it then returns 409
- [x] `sign_off_claim` on a claim that isn't waiting for sign-off returns 409; an unknown handler returns 404
- [x] A second `decide_claim` on a decided claim returns 409
- [x] `GET /api/claims` shows each claim's state, decision and payout after these moves
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 3: The UnderCover Agent

**Builds:**

- `backend/instructions.md` and `get_instructions`. The instructions tell the agent to read the claim, the policy and the claim history; check the claim against the wording (the trip dates, waiting periods, required documents, exclusions, per-item limits, carrier payments, deductible and maximums); decide; work out the payout with section 10; give two or three sentences of reasons and the policy section; then record the decision, and pay only approvals of $1,000 or less.
- `agent/main.py`: the five tools and `run(claim_id, thread_id)`, which fetches the instructions, starts the claim, streams the agent and records each step. The model stays `openai/gpt-6-luna` at low reasoning, or `MODEL_NAME`.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order and `uv run -m agent CLM-1001` works one, printing a line per claim with its decision, payout and state. It uses the claim id as the thread id.

**Why this way:** the model only chooses what to read and what to decide. Starting the claim, recording the steps and enforcing the limit are code, so they happen every time.

**Success criteria:**

- [x] `GET /api/instructions` returns the instructions followed by the full policy wording
- [x] A pytest with a stub model runs CLM-1001 through `run()`: the tools are called against the backend, the claim ends `decided` with a $420.00 payment, and `list_steps` holds every tool call, tool result and the final message
- [x] A pytest with a stub model approves CLM-1002 for $1,150.00 and tries to pay: the tool returns the 403 refusal as text, the run finishes, and the claim is `awaiting_sign_off` with no payment
- [x] A pytest checks `uv run -m agent` works only the waiting claims, in queue order, and that a claim that isn't waiting prints the backend's refusal and exits with code 1
- [x] Searching `agent/` outside its tests for `data/`, `evals` and imports from `backend` finds nothing
- [x] With `npm run dev` running, `uv run -m agent CLM-1001` on the real model prints a decision for CLM-1001, and `GET /api/claims/CLM-1001/steps` shows it read the claim, the policy and the claim history before deciding, with reasons and a policy section in its decision
- [x] `uv run -m backend.seed` resets CLM-1001 to waiting afterwards
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 4: The dashboard, the queue and the instructions

**Builds:**

- The brand: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts; the colors and surfaces as CSS variables, with a light and a dark mode that follow the system setting; rounded panels with no outlines. The states use Marigold (waiting), Cerulean (in progress), Coral (waiting for sign-off) and Sea Green (decided).
- `react-router` with a header and two links, Queue and Instructions. The health page goes.
- The queue page: a count for each state, then a table in queue order with the claim id, customer, type, amount claimed, submitted date, state, decision and payout. Each row links to its claim. It refreshes every two seconds.
- The instructions page: the text from `get_instructions`, read only.
- Playwright moves to its own servers and database (decision 9), and the health test is replaced by tests of these pages.

**Why now:** with the backend and agent working, the dashboard can be built against real data. The queue comes first because it's the handlers' home page.

**Success criteria:**

- [x] Vitest tests with a stubbed `fetch` cover the queue (rows, state labels, counts, money as `$1,150.00`), the instructions page, and the message shown when the backend is down
- [x] Playwright: the queue shows 25 claims with CLM-1001 first, and a count of 25 waiting
- [x] Playwright: the instructions page shows the instructions and the policy wording, with no inputs or buttons to change them
- [x] Playwright: after a test starts a claim through the API, the queue shows it as In progress without a reload
- [x] `npm run check:python` still passes, and `npm run check:ts` and `npm run e2e` pass, with vitest coverage of 80% or more
- [x] With the Playwright MCP server on `npm run dev`: the queue at localhost:5173 uses the brand's fonts and colors, and reads well in light and in dark mode (checked with screenshots)

## Phase 5: The claim page

**Builds:** `/claims/:claimId`, with:

- the claim id, state, summary, customer and dates
- the story, the items with their amounts, and each document with its type and text
- the policy (plan, add-ons, purchase date, trip dates and cost, travelers) and the claim history
- the decision: approve, decline or refer, the payout, the reasons, the policy section and when it was made; then the payment, or "Waiting for sign-off" with a handler picker and a Sign off button
- the agent's steps as a timeline: tool calls with their inputs, tool results folded away until opened, and the agent's messages. It refreshes every second while the claim is in progress.

**Why this way:** this is where a handler checks the agent's work, so the decision sits next to the evidence it was based on, and the steps show how the agent got there.

**Success criteria:**

- [x] Vitest tests cover each state of the page: waiting, in progress with steps arriving, waiting for sign-off (the sign-off sends the chosen handler and the page updates), and decided as approved and paid, declined and referred
- [x] Playwright: CLM-1001's page shows the story, the 3 items, the 4 documents, the Premium policy and the earlier claim CLM-0412
- [x] Playwright: as the test plays the agent through the API (start, steps, approve $420.00, pay), the steps appear on the open page without a reload, then the decision and "Paid $420.00"
- [x] Playwright: after the test approves CLM-1002 for $1,150.00 and its payment is refused, the page shows Waiting for sign-off; choosing Dana Whitfield and Sign off shows Decided, Paid $1,150.00 and signed off by Dana Whitfield
- [x] `npm run check` passes, with vitest coverage of 80% or more
- [x] With the Playwright MCP server: a claim page for each decision reads well in light and in dark mode, and long documents and tool results don't break the layout

## Phase 6: The pilot end to end

**Builds:** no new features. This phase runs the whole queue on the real model with the dashboard open, fixes what that turns up, and finishes `docs/STATUS.md`.

**Why:** the stub-model tests prove the plumbing, but only a real run shows the agent reading, deciding and paying across every kind of claim, and the steps arriving live.

**Success criteria:**

- [x] After `uv run -m backend.seed`, `uv run -m agent` works all 25 claims in queue order, and none is left waiting or in progress
- [x] With the Playwright MCP server, while the agent runs: the queue shows the claim in progress, and its page shows the steps arriving
- [x] Every claim approved over $1,000 is waiting for sign-off with no payment, and every other approval is paid its approved payout (checked with `GET /api/claims` and each claim's `GET /api/claims/{id}`)
- [x] Signing off one waiting claim in the dashboard pays it and marks it decided
- [x] A summary of the run for you: the number of approvals, declines and referrals, the approvals waiting for sign-off, and the total paid
- [x] `docs/STATUS.md` says what's built and how to run it: `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed` and `npm run check`
- [x] `npm run check` passes

## Notes

- **Model spend.** Phase 3 runs one claim on GPT-6 Luna and Phase 6 runs all 25. The whole queue is roughly a million input tokens, much of it the cached instructions. To spend nothing, set `MODEL_NAME=openrouter/free` in `.env`, with less reliable decisions.
- **The backend has to be running for the agent.** `npm run dev` starts it; the agent talks to `http://localhost:8000`.

## Changes during the build

- **Ports.** The end-to-end backend uses port 8010, not 8001, because Docker Desktop holds 8001 on this machine.
- **Refusals in the command line.** `run()` raises `Refused` with the backend's reason when a claim can't be started, so `uv run -m agent` prints it and exits with code 1. Catching httpx's error didn't work in tests, because the FastAPI test client is built on `httpx2`.
- **Steps after the decision.** The real run showed the agent recording the payment and its final message after the claim is decided, so the claim page now refreshes its steps every second, not only while the claim is in progress. Regression tests cover it.
- **An approval needs a payout above $0.00.** In the real run the agent approved CLM-1013 for $0.00 by mistake, then tried to decline it and was refused, because a decision is final. The backend now refuses an approval with no payout, as it already refused a decline or referral with one, so the agent can't make that mistake. CLM-1013 was reset and run again, and the agent declined it.
- **No reloads during checks.** The dashboard's dev server ignores `dashboard/coverage/`, so running the checks no longer reloads an open dashboard.
