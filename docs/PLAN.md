# Plan: the claims pilot

This plan builds the pilot described in `docs/SPEC.md`: a backend that holds the claims queue, the UnderCover Agent that works the queue, and a dashboard where the claims team watches it. It is built in six phases, each one on top of the last.

## The shape of it

```
data/*.json, policy_wording.md ──seed──> SQLite (undercover.db)
                                              │
                                     FastAPI backend (backend/)
                                     /api/... one operation each
                                    ╱                         ╲
              UnderCover Agent (agent/)                Dashboard (dashboard/)
              create_agent + tools that                React: queue, claim,
              call the API, nothing else               live steps, sign-off,
                                                       instructions
```

The backend is the only thing that touches the database. The agent and the dashboard both go through the same API, so the payment rule lives in one place and the agent cannot get around it.

## Key decisions

- **SQLite with the standard library's `sqlite3`.** No ORM: the pilot has a handful of tables, and nested data (a claim's items and documents, a customer's earlier claims) is stored as JSON in a column. The database file is `undercover.db` at the repo root (already ignored by git). The environment variable `UNDERCOVER_DB` points it elsewhere, which the tests and the end-to-end run use.
- **Seeding.** On startup the backend creates and seeds the database if the file does not exist. `uv run -m backend.seed` rebuilds it from `data/`, putting every claim back to waiting. The seed reads only `company.json`, `plans.json`, `policies.json`, `customers.json`, `handlers.json`, `claims.json` and `policy_wording.md`. It never reads `data/evals/`, `data/security/`, `knowledge.json` or the claims manual.
- **Claim states.** `waiting`, `in_progress`, `awaiting_sign_off`, `decided`, shown as Waiting, In progress, Waiting for sign-off and Decided. The seed turns the data's `open` into `waiting`.
- **The payment rule is enforced by the backend.** Recording a decision and paying are separate operations, as the tech stack asks. An approval with a payout over the company's `payout_approval_limit` ($1,000, read from `company.json`) moves the claim to `awaiting_sign_off`, and `pay_claim` refuses it with a 409 until a handler signs off. `pay_claim` also refuses an amount that differs from the approved payout, a second payment, and a payment on a claim that was not approved. The handler's sign-off releases the payment, which the backend records (no real money moves).
- **What the agent sees.** The claim endpoint returns the claim, its policy, the plan's limits, the add-ons, and the customer's name and earlier claims. It does not return the customer's email, phone, address or date of birth: nobody needs them to decide a claim.
- **The agent's instructions live in the backend**, in `backend/instructions.md`, served read-only by `GET /api/instructions`. The agent fetches them at the start of each run, so the instructions the team reads on the dashboard are exactly the ones the agent uses.
- **Steps are recorded by the runner, not by the model.** `run()` streams the agent's progress and posts each step to the backend: a tool call with its inputs, the tool's result, or the model's reply. The model cannot skip or invent steps. The dashboard polls the claim every two seconds while it is in progress, showing each tool call with its inputs and folding long results until clicked.
- **Dashboard routing with React Router**, so each claim has its own address, such as `/claims/CLM-1001`.
- **End-to-end tests run on their own servers** (backend on port 8001 with a fresh database, dashboard on port 5174), so `npm run check` never wipes the queue you are working on in `npm run dev`.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | operation_id | What it does |
|---|---|---|
| `GET /api/health` | `health` | Already built |
| `GET /api/claims` | `list_claims` | The queue in order: id, customer name, type, summary, amount claimed, submitted date, status |
| `GET /api/claims/{claim_id}` | `get_claim` | The claim in full with its policy, plan, customer history, decision, payment and steps |
| `GET /api/policy-wording` | `get_policy_wording` | The policy wording as Markdown |
| `GET /api/instructions` | `get_instructions` | The agent's instructions as Markdown |
| `GET /api/handlers` | `list_handlers` | The claims handlers |
| `POST /api/claims/{claim_id}/start` | `start_claim` | Marks a waiting claim in progress (or restarts one left in progress) |
| `POST /api/claims/{claim_id}/steps` | `add_step` | Records one step of the agent's work: thread id and text |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | Records approve, decline or refer, the payout, the reason and the policy section |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | Pays the approved amount, if the rule allows it |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | A handler signs off a payout over the limit, which releases the payment |

---

## Phase 1: Backend records and read API

Builds the database, the seed, and the read operations: `list_claims`, `get_claim`, `get_policy_wording`, `get_instructions` and `list_handlers`. A first version of `backend/instructions.md` goes in here so the endpoint has something to serve; Phase 3 writes it properly. This comes first because the agent and the dashboard both stand on it.

Files: `backend/db.py` (connection, schema, seed), `backend/seed.py` (the `uv run -m backend.seed` command), `backend/main.py`, `backend/instructions.md`, tests in `backend/tests/`.

Success criteria:

- [x] `uv run -m backend.seed` creates `undercover.db` and prints how many claims, policies, customers and handlers it loaded (25, 50, 49, 3).
- [x] `GET /api/claims` returns 25 claims in queue order, CLM-1001 first, every one with status `waiting`.
- [x] `GET /api/claims/CLM-1001` returns the story, three items, the documents, policy POL-2001 on the Premium plan with its limits, and Maya Patel's earlier claim CLM-0412, with no email, phone, address or date of birth.
- [x] `GET /api/claims/CLM-9999` returns 404.
- [x] `GET /api/policy-wording` returns the wording, starting "# UnderCover Travel Insurance: Policy Wording".
- [x] `GET /api/instructions` and `GET /api/handlers` return the instructions and the three handlers.
- [x] Every route in `/openapi.json` has an `operationId` and a summary, checked by a test.
- [x] `grep -rn "evals" backend agent` finds nothing outside tests.
- [x] Tests run against a temporary database via `UNDERCOVER_DB`; `npm run check:python` passes with coverage at 80% or more.

## Phase 2: The claim workflow and the payment rule

Builds the write operations: `start_claim`, `add_step`, `record_decision`, `pay_claim` and `sign_off_claim`, with the state changes between them. This is the part of the system that must hold even if the agent misbehaves, so it is tested directly against the API before any model is involved.

Rules the backend enforces:

- `start_claim` works on a claim that is waiting or in progress, and clears earlier steps when it restarts one.
- `record_decision` works only on a claim in progress. `decision` is `approve`, `decline` or `refer`; the payout must be more than zero for an approval and zero otherwise; the reason and the policy section must not be empty. An approval over the limit moves the claim to `awaiting_sign_off`; anything else moves it to `decided`.
- `pay_claim` pays only an approved claim, only the approved amount, only once, and only after a sign-off when the payout is over the limit. Each refusal is a 409 with a message that says why.
- `sign_off_claim` works only on a claim awaiting sign-off, by a known handler who `can_approve_over_limit`. It records the sign-off and the payment and moves the claim to `decided`.

Success criteria:

- [x] Tests walk each path: approve under the limit and pay; decline; refer; approve over the limit, try to pay (409), sign off, and see the payment recorded with the handler's id.
- [x] Tests show `pay_claim` refuses: a claim over the limit without sign-off, an amount different from the payout, a second payment, a declined or referred claim, and a claim with no decision.
- [x] A payout of exactly $1,000.00 is paid without sign-off; $1,000.01 needs one.
- [x] `record_decision` on a waiting or decided claim returns 409; an approval with a zero payout returns 422.
- [x] `sign_off_claim` with an unknown handler returns 404, and on a claim not awaiting sign-off returns 409.
- [x] `grep -rn 1000 backend --include=*.py` finds nothing outside `backend/tests/`: the limit comes only from `company.json`.
- [x] `GET /api/claims/{id}` shows the decision, the payment and the steps in order.
- [x] With the backend running, the same over-the-limit sequence done with `curl` gives the same responses.
- [x] `npm run check:python` passes.

## Phase 3: The UnderCover Agent

Replaces the hello-world agent with the real one. `run(claim_id, thread_id)` marks the claim in progress, fetches the instructions from the backend, and runs `create_agent` with four tools, each a thin call to the API:

- `get_claim(claim_id)`: the claim, policy, plan and history, without the dashboard-only fields (steps, decision, payment).
- `get_policy_wording()`: the wording.
- `record_decision(claim_id, decision, payout, reason, policy_section)`.
- `pay_claim(claim_id, amount)`: when the backend refuses, the tool returns the backend's message to the model instead of raising, so the agent can say the payment waits for sign-off.

As the agent works, `run()` posts each step to the backend. The instructions in `backend/instructions.md` tell the agent to read the claim and the wording, check cover, dates, exclusions and documents, work out the payout with section 10 of the wording, refer when it needs judgment or a document is missing, explain the decision in two or three sentences, name the section, record the decision, and pay when it approves. They contain no answers to particular claims.

`agent/__main__.py` gives the command line: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. Each run gets a new thread id. It prints one line per claim, such as `CLM-1001  approve  $420.00`, then the count of each decision. If one claim fails, for example because the model errors, it prints the failure and moves on to the next claim. The model is `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME` when it is set, as it is today.

Success criteria:

- [x] Stub-model tests (no real model) drive `run()` through a full approval under the limit, a decline, and an approval over the limit where `pay_claim` is refused; each ends with the right claim state and the steps recorded in the backend.
- [x] A test shows the agent's tools only call the backend's API, using the backend app in a test client, as the current tests do.
- [x] A test of `__main__` shows that with no argument it works only waiting claims, in queue order, and with an id it works that one claim.
- [x] A stub-model test of the queue run shows one printed line per claim and the counts, and when one claim fails it reports the failure and still works the claims after it.
- [x] `npm run check:python` passes with coverage at 80% or more.
- [x] With `OPENROUTER_API_KEY` in `.env` and the backend running, `uv run -m agent CLM-1001` records a decision with a reason and a policy section, and `GET /api/claims/CLM-1001` shows it with its steps.
- [x] A live run on a claim the agent approves for more than $1,000 leaves it at `awaiting_sign_off` with no payment, and its steps show the blocked payment.

## Phase 4: Dashboard, the queue and the claim

Builds the two main screens in the UnderCover brand.

- **The queue** (`/`): counts for each state, then a table of claims with id, customer, type, amount claimed, submitted date and a status badge. Each row opens the claim. The page refreshes every few seconds so statuses change as the agent works.
- **The claim** (`/claims/:claimId`): the summary, the story, the items, the documents, the policy and plan, the customer's earlier claims, and the decision panel: approve, decline or refer, the payout, the reason, the policy section and the payment state (paid, waiting for sign-off, or none). An unknown claim id shows "Claim not found".

Brand: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts; light and dark mode by the system setting; rounded panels with no outline. The states use the brand's order: Decided in Sea Green, Waiting in Marigold, Waiting for sign-off in Coral, In progress in Cerulean. Money shows as $1,250.00 and ids and amounts in JetBrains Mono.

Files: `dashboard/src/` split into small components (`QueuePage`, `ClaimPage`, `StatusBadge`, an `api.ts` with typed fetch calls and the response types, a `format.ts` for money and dates), one stylesheet, with vitest tests beside them.

Success criteria:

- [x] Vitest tests, with `fetch` stubbed, cover the queue table and counts, the claim page with and without a decision, the not-found page, the status badges and the money format (`1150` shows as `$1,150.00`).
- [x] `npm run check:ts` passes: Prettier, ESLint, tsc in strict mode with no `any`, and coverage at 80% or more.
- [x] With `npm run dev`, checked with the Playwright MCP server: the queue at `http://localhost:5173` shows 25 claims; clicking CLM-1001 opens its page with the story, items, documents, policy and history.
- [x] Browser, `/claims/CLM-9999` shows "Claim not found".
- [x] Browser, with `browser_evaluate`: body text uses Instrument Sans, ids and amounts use JetBrains Mono, and the page background is `#F0F4F5` in light mode and `#04232E` after `browser_emulate_media` switches to dark.
- [x] Browser: screenshots in light and dark mode show rounded panels with no outlines, no one-edge borders and no gradients.
- [x] Browser: `browser_console_messages` shows no errors on any page, apart from the 404 behind the not-found page.

## Phase 5: Dashboard, live steps, sign-off and instructions

Builds the rest of what the team needs to see.

- **Live steps** on the claim page: a numbered list of the agent's steps, refreshed every two seconds until the claim is settled (decided or waiting for sign-off) and the agent's final reply is in, so the page also catches a claim the agent picks up while it is open, and the payment and reply that follow the decision. It stops refreshing after an error, such as an unknown claim. Tool calls show the tool's name and inputs, tool results are folded and open on click, and the agent's messages show in full.
- **Sign-off** on a claim waiting for sign-off: the payout, a choice of handler and a Sign off button. After signing off the page shows the payment as paid, with who signed off.
- **The agent's instructions** (`/instructions`): the Markdown rendered read-only, linked from the header.
- A small header with the UnderCover name and links to the queue and the instructions.

Success criteria:

- [x] Vitest tests cover the steps list, its folding and its polling (with fake timers), the sign-off form and the call it makes, including an error from the backend, and the instructions page.
- [x] Browser: tool calls show their name and inputs, tool results open on click, and `browser_console_messages` shows no errors.
- [x] `npm run check:ts` passes.
- [x] Checked with the Playwright MCP server: while `uv run -m agent CLM-1001` runs, the claim page shows the status move to In progress and the steps appear one by one, then the decision.
- [x] Checked with the Playwright MCP server: on a claim waiting for sign-off, choosing a handler and signing off shows the payment as paid and the claim as Decided, and the queue shows the new status.
- [x] The instructions page shows the same text as `backend/instructions.md`, with no way to edit it.

## Phase 6: End-to-end tests, the full run, and the docs

Makes the end-to-end tests cover the pilot, runs it on the queue, and brings the docs up to date.

- Playwright starts its own backend on port 8001 with a fresh database (`UNDERCOVER_DB=e2e.db`, seeded on start) and its own dashboard on port 5174, whose proxy reads the backend address from an environment variable that defaults to port 8000.
- End-to-end tests (no model): the queue shows 25 waiting claims; a claim page shows its story; the instructions page shows the instructions; the agent at work, where the test starts a claim and records steps and a decision through the API while the page, without a reload, shows In progress, each step, then Decided; and the sign-off journey, where the test uses the API to start a claim, record an approval over $1,000 and see `pay_claim` refused, then signs it off in the browser and sees it decided and paid.
- `docs/STATUS.md` says what is built and how to run it: `npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check`.

Success criteria:

- [ ] `npm run e2e` passes while `npm run dev` is also running, and the dev database is unchanged afterwards.
- [ ] `uv run -m backend.seed`, then `uv run -m agent` with the backend running, works every waiting claim in queue order, leaving each one decided or waiting for sign-off. (This uses about 25 model calls' worth of a run; with `MODEL_NAME=openrouter/free` it costs nothing.)
- [ ] Checked with the Playwright MCP server: after the run, the queue shows no waiting claims, and the claims over $1,000 that the agent approved show Waiting for sign-off with no payment.
- [ ] `docs/STATUS.md` is up to date and every command in it works as written.
- [ ] `npm run check` passes in full.

## Not in this plan

These are out of scope for the pilot, as `docs/SPEC.md` says, or come in a later build:

- The claims manual; the agent works from the policy wording alone.
- Scoring the agent against the handlers' decisions in `data/evals/`, which the pilot never opens.
- Sign-in, real payments and messages to customers.
- A handler overturning the agent's decision, or sending a claim back; sign-off is the only handler action the spec asks for.
- Durable agent state across runs; the thread id is recorded with each step but nothing is checkpointed yet.
