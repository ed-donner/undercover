# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds the claims queue, the UnderCover Agent that decides claims through the backend's API, and a dashboard where the handlers watch the queue, read each claim and its decision, follow the agent as it works, sign off large payouts and read the agent's instructions.

## The approach

**One source of truth.** The backend owns all the data and every rule. The agent and the dashboard only call its API. That is why the $1,000 sign-off rule lives in the backend's pay operation, not in the agent's instructions: the payment is blocked even if the agent tries to pay.

**Claim states.** A claim moves through four states, which match the spec:

| State | Label on screen | Meaning | Set by |
|---|---|---|---|
| `waiting` | Waiting | In the queue, not started | The seed, or a run that ended without a decision |
| `in_progress` | In progress | The agent is working on it | Starting a run |
| `awaiting_signoff` | Waiting for sign-off | Approved with a payout over $1,000, payment held | Recording an approve over the limit |
| `decided` | Decided | Declined, referred or approved | Recording a decision, or a handler's sign-off |

The decision (approve, decline or refer) is shown alongside the state, so a referred claim is easy to spot in the queue.

**Decisions.** A decision is `{decision, payout, calculation, reason, policy_section}`. `calculation` shows how the payout was worked out, such as "$245.00 + $95.00 + $80.00 = $420.00; no deductible on Trip Delay", so a handler can check the arithmetic, which is the part the spec singles out ("work out the payout"). The backend checks the decision is sensible: it can be recorded once, only on a claim in progress; an approve has a payout above 0 and no more than the amount claimed; a decline or a refer has a payout of 0.

**Payment.** Paying is its own operation that takes the amount, as the tech stack asks. It succeeds only when the claim has an approve decision, the amount equals the approved payout, the claim is not paid yet, and either the payout is $1,000.00 or less or a handler has signed off. Money is compared in whole cents so floating point cannot get in the way. A handler's sign-off releases the held payment. An approved claim that the agent did not pay shows as "Approved, not paid", so a missed payment is visible rather than silent.

**What the agent sees and can do.** Its tools read the claim, the policy with its plan's limits, deductible and add-ons, the customer's claim history (not their contact details, which it does not need) and the policy wording. Its two write tools, recording a decision and paying, are bound to the claim the run is for, so the model cannot act on any other claim. It has no tool for sign-off. The backend never loads `data/evals/`, `data/security/`, `data/claims_manual.md` or `data/knowledge.json`, so the agent cannot reach them.

**Following the agent.** Rather than asking the model to report its own progress, the agent's runner streams the agent's steps and records each one with the backend: each tool call with its inputs, each tool result and the final reply. The dashboard polls the steps while the claim is in progress. This is reliable and costs no extra tokens.

**Runs that go wrong.** If a run fails, or ends without recording a decision, the runner records a step that says so and releases the claim back to `waiting`, as long as no decision was recorded. When the backend starts, it releases any claim left `in_progress`, because runs happen inside the backend and do not survive a restart (including `--reload` during development).

**Instructions.** The agent's system prompt lives in `backend/instructions.md` and is served by the API. The agent fetches it at the start of each run, and the dashboard shows the same text read only.

**Out of scope for the pilot**, per the spec and the course plan: the claims manual, sign-in, real payments, messages to customers, a handler overriding the agent's decision, and an evaluation runner against `data/evals/` (evaluations arrive with a later brief). I will not open `data/evals/`.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. Request bodies are Pydantic models with every field required. Refusals return 409 with a plain-English reason; unknown ids return 404.

| Method and path | `operation_id` | Used by |
|---|---|---|
| `GET /api/health` | `health` | Dashboard |
| `GET /api/claims` | `list_claims` | Dashboard |
| `GET /api/claims/{claim_id}` | `get_claim` | Agent, dashboard |
| `GET /api/policies/{policy_id}` | `get_policy` | Agent, dashboard |
| `GET /api/customers/{customer_id}` | `get_customer` | Dashboard |
| `GET /api/customers/{customer_id}/history` | `get_claim_history` | Agent, dashboard |
| `GET /api/policy-wording` | `get_policy_wording` | Agent |
| `GET /api/instructions` | `get_instructions` | Agent, dashboard |
| `GET /api/handlers` | `list_handlers` | Dashboard |
| `POST /api/claims/{claim_id}/run` | `run_agent` | Dashboard |
| `POST /api/claims/{claim_id}/start` | `start_claim` | Agent runner |
| `POST /api/claims/{claim_id}/release` | `release_claim` | Agent runner |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | Dashboard |
| `POST /api/claims/{claim_id}/steps` | `record_step` | Agent runner |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | Agent |
| `POST /api/claims/{claim_id}/pay` | `pay_claim` | Agent |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off` | Dashboard |

`start_claim` refuses a claim that is not `waiting`, so a claim is never worked twice at once. `release_claim` refuses a claim that is not `in_progress` or already has a decision.

## The data store

SQLite through Python's built-in `sqlite3`, with a new connection for each request so the agent's background runs and the API do not share one. Queries always use parameters, never string formatting. The database is `backend/undercover.db` (added to `.gitignore`), or the path in `UNDERCOVER_DB`, so each test and the end-to-end run use their own file. On startup the backend creates the tables and seeds them from `data/` if the database is empty. `uv run -m backend.seed` resets it to the seed data.

Tables: `claims` (id, status and the claim as JSON, without the seed's `status` field), `policies`, `customers`, `plans`, `handlers`, `decisions`, `payments`, `sign_offs` and `steps` (claim id, thread id, sequence, kind, text, time). Nested data stays as JSON, since nothing queries inside it yet. The settings in `data/company.json`, such as the $1,000.00 approval limit, and the policy wording in `data/policy_wording.md` are read from their files.

## How each phase ends

As `docs/PROCESS.md` says: tests with the code, every criterion checked, criteria ticked here, `docs/STATUS.md` updated and a commit through the pre-commit hook.

---

## Phase 1: The backend's records

Build the database, the seed and the read operations: `list_claims`, `get_claim`, `get_policy` (with its plan's limits and deductible, which benefits the deductible applies to, and the details of its add-ons), `get_customer`, `get_claim_history`, `get_policy_wording` and `list_handlers`.

**Why first:** everything else reads these records.

Success criteria:

- [x] `uv run -m backend.seed` creates the database with 25 claims, all `waiting`, 50 policies, 49 customers, 3 plans and 3 handlers
- [x] `GET /api/claims` returns 25 claims, each with its id, customer name, claim type, amount claimed, submitted date, state, and decision and payout when there is one
- [x] `GET /api/claims/CLM-1001` returns the full claim, with its story, three items and its documents
- [x] `GET /api/policies/POL-2001` returns the policy with the Premium plan's limits, the $50.00 deductible and the benefits it applies to
- [x] `GET /api/customers/CUS-3001/history` returns CLM-0412 and no contact details
- [x] `GET /api/policy-wording` returns the wording, starting with its title
- [x] `GET /api/claims/CLM-9999` and `GET /api/policies/POL-9999` return 404
- [x] A test confirms the seed reads no file under `data/evals/` or `data/security/`
- [x] Each test runs on its own database in a temporary folder, through `UNDERCOVER_DB`
- [x] A test walks `app.openapi()` and confirms every operation has an `operation_id`, a description, and no optional parameters or body fields
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 2: The claim workflow and the sign-off rule

Build `start_claim`, `release_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off` and `get_instructions`, and write a first `backend/instructions.md`. Recording an approve over $1,000.00 moves the claim to `awaiting_signoff`; any other decision moves it to `decided`. `pay_claim` and `record_decision` enforce the rules in "Decisions" and "Payment" above. `sign_off` takes a handler id, checks the handler may approve over the limit, records the sign-off and the payment, and moves the claim to `decided`. On startup, claims left `in_progress` go back to `waiting`.

**Why now:** the rules the spec cares most about sit here, and they can be tested in full without a model.

Success criteria:

- [x] `start_claim` moves a `waiting` claim to `in_progress`; a second `start_claim` returns 409
- [x] `release_claim` moves an `in_progress` claim with no decision back to `waiting`, and returns 409 once a decision exists
- [x] `record_decision` on a `waiting` claim returns 409; a second decision on the same claim returns 409
- [x] An approve with a payout of 0, or more than the amount claimed, returns 422 or 409; a decline with a payout above 0 is refused
- [x] A recorded decline or refer moves the claim to `decided`
- [x] On CLM-1001, an approve of $420.00 moves the claim to `decided` and `pay_claim` with 420.00 records the payment
- [x] `pay_claim` with a different amount, a second time, or on a declined claim returns 409
- [x] At the limit: an approve of exactly $1,000.00 pays without sign-off; an approve of $1,000.01 moves to `awaiting_signoff`
- [x] On CLM-1003, an approve of $2,400.00 moves the claim to `awaiting_signoff`, and `pay_claim` with 2400.00 returns 409 saying a handler's sign-off is needed, with no payment recorded
- [x] `sign_off` with HND-01 on that claim records the sign-off and the payment and moves it to `decided`; on a claim not awaiting sign-off it returns 409; an unknown handler returns 404
- [x] `get_claim` includes the decision, the payment and the sign-off when they exist
- [x] Steps come back from `list_steps` in the order they were recorded, each with its thread id
- [x] A claim left `in_progress` is `waiting` again after the backend starts up
- [x] `GET /api/instructions` returns the text of `backend/instructions.md`
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 3: The UnderCover Agent

Replace the hello-world agent. `run(claim_id, thread_id)` fetches the instructions, calls `start_claim`, and runs a `create_agent` agent with these tools, each a call to the backend:

- Read: `get_claim(claim_id)`, `get_policy(policy_id)`, `get_claim_history(customer_id)`, `get_policy_wording()`
- Write, bound to the run's claim: `record_decision(decision, payout, calculation, reason, policy_section)` and `pay_claim(amount)`

It streams the agent's steps and records each with `record_step`. When the backend refuses something (a 404 or a 409), the tool returns the refusal to the model as its result, so the agent can carry on. If the run raises an error or ends without a decision, the runner records a step that says so and calls `release_claim`. `run_agent` in the backend checks the claim is `waiting` (409 otherwise), starts `run` in a background task with a new thread id and returns it. `uv run -m agent CLM-1001` runs one claim from the command line. The backend's address is `http://localhost:8000`. The model is `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME` if set.

The instructions tell the agent to read the claim, the policy, the history and the wording; check the dates, the filing window, the waiting periods, the exclusions and the add-ons; work out the payout from the plan's limits and deductibles as section 10 of the wording describes; record the decision with a reason of two or three sentences, the calculation and the section it relies on; and pay when it approves. They say to refer a claim when the wording does not settle it or information is missing, and to decide from the policy wording alone.

**Why this way:** the agent holds no data and no rules of its own, so it can do only what the API allows, and every step it takes is visible.

Success criteria:

- [x] The agent's tools are exactly the six above, with no sign-off tool, and the write tools take no claim id
- [x] With a stub model, a run on CLM-1001 calls the read tools, records an approve and a payment, records every step, and leaves the claim `decided` and paid
- [x] With a stub model that approves $2,400.00 on CLM-1003 and then calls `pay_claim`, the payment is refused, the refusal appears in the steps, and the claim ends `awaiting_signoff` with no payment
- [x] With a stub model that declines, the claim ends `decided` with a payout of 0
- [x] With a stub model that raises an error, and with one that ends without a decision, the claim returns to `waiting` with a step saying why
- [x] `POST /api/claims/CLM-1001/run` returns a thread id and starts the run (tested with the runner stubbed); on a claim that is not waiting it returns 409
- [x] No test calls a real model
- [x] With the backend running, `uv run -m agent CLM-1001` on the real model records a decision with a reason, a calculation and a policy section, and prints the agent's reply (one live run, a few cents)
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 4: The dashboard shell and the queue

Set up the brand: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts, the palette and surfaces in `docs/BRAND.md` as CSS variables, and light and dark modes from the system setting. Add a header with navigation between the Queue and the Instructions, using simple hash routes rather than a router library. The queue page shows a count for each state and a table of claims with id, customer, type, amount claimed, submitted date, a state badge, and the decision and payout once there is one. State colors: Cerulean for waiting, Marigold for in progress, Coral for waiting for sign-off and Sea Green for decided, darkened or lightened for text as the brand asks. The page refreshes every few seconds so runs show up as they happen. A shared `formatMoney` gives `$1,250.00`, and ids and amounts are set in JetBrains Mono.

Success criteria:

- [x] vitest tests cover the queue table, the state counts, `formatMoney` and the routing, with the API mocked
- [x] In the browser through the Playwright MCP server, `npm run dev` shows the queue with 25 claims, all waiting, amounts such as `$420.00`, in the brand fonts and colors
- [x] The page reads well in light and dark mode (checked with both color schemes in the browser)
- [x] `npm run check:ts` passes with coverage of 80% or more, strict mode and no `any`

## Phase 5: The claim page and the instructions page

Clicking a claim opens its page: the summary and state, the story, the items and documents, the policy with its plan and add-ons, and the customer's claim history. A decision panel shows the decision, the payout, the calculation, the reason and the policy section, with the payment status: paid, held for sign-off, or approved and not paid. A "Run agent" button starts the agent on a waiting claim and is disabled once clicked. The activity panel lists the latest run's steps in order, polling every second while the page is open, since the agent keeps working (paying and replying) after the claim is decided; long tool results, such as the policy wording, are collapsed. A claim waiting for sign-off shows the held payout and a sign-off control where a handler picks their name and signs off. The Instructions page shows the agent's instructions, read only.

Success criteria:

- [x] vitest tests cover each state of the claim page (waiting, in progress with steps, waiting for sign-off, decided and paid, approved and not paid), the run button, the sign-off and the instructions page
- [x] In the browser, CLM-1001 shows its story, three items, its documents, the Premium plan and the customer's earlier claim
- [x] In the browser, running the agent on a claim shows its steps appearing one by one and then its decision, calculation, reason and policy section (one live run)
- [x] In the browser, a claim approved over $1,000 through the API shows "Waiting for sign-off" with the payout held; signing off as Dana Whitfield marks it paid and decided
- [x] The Instructions page shows the same text as `backend/instructions.md`, with nothing editable
- [x] `npm run check:ts` passes with coverage of 80% or more

## Phase 6: End-to-end tests and handover

Playwright starts its own backend and dashboard on their own ports (backend 8100, dashboard 5180, with the dashboard's API proxy target taken from an environment variable) and on a fresh database in the system's temp folder, reseeded before the run. (Not under `e2e/test-results/`, which Playwright clears at the start of a run while the backend may hold the file open.) It never reuses a running development server, so the tests never touch the development data. The tests set up decisions through the API, never through a model. Update `docs/STATUS.md` with what is built and how to run it.

Success criteria:

- [x] An e2e test: the queue shows 25 claims and opening CLM-1001 shows its story
- [x] An e2e test: a decline recorded through the API shows on the claim page with its reason and policy section, and the queue shows the claim as decided
- [x] An e2e test: an approve over $1,000 recorded through the API shows as waiting for sign-off, a payment attempt through the API is refused, and signing off in the dashboard marks it paid
- [x] An e2e test: the Instructions page shows the instructions
- [x] `npm run e2e` passes while `npm run dev` is running too, and the development database is unchanged afterwards
- [x] `npm run check` passes in full: ruff, pyright, pytest, Prettier, ESLint, tsc, vitest and Playwright
- [x] `docs/STATUS.md` describes the pilot, how to run it, how to run the agent and how to reset the data
