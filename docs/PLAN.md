# Plan: the claims pilot

The pilot from `docs/SPEC.md` has three parts. The backend holds the claims queue. The UnderCover Agent decides claims through the backend's API. The dashboard lets the handlers watch the queue, read each claim and the agent's steps, and sign off payouts over $1,000.

The work is in six phases. Each phase ends with its tests written, every success criterion checked, `docs/STATUS.md` updated and a commit. Commits include only the files the build changes, so your modified notebooks stay out of them.

## Before Phase 1: a green baseline

`npm run check` fails today, before any code is written. `ruff format --check` flags three files in `community_contributions/msr_sajid/`. That folder has its own `pyproject.toml`, so ruff treats it as a separate project and checks it. Everything else passes: ruff lint, pyright, pytest (97% coverage), Prettier, ESLint, tsc, vitest and Playwright. The pre-commit hook runs `npm run check:python`, so the first Python commit would fail.

Ed has fixed it upstream in `162c422` ("Format msr_sajid's contribution with ruff, so npm run check passes again"). `origin/main` is 59 commits ahead of this branch. They touch only `community_contributions/`, one guide and one Week 1 Day 5 notebook: nothing in `docs/`, the product, `data/`, the configs, the lock files or the three notebooks you have changed. To bring them in, follow the course's git guide for a branch of your own:

```
git pull --no-rebase origin main
```

This needs your OK. I'm not proposing to exclude `community_contributions/` from ruff, since PROCESS.md rules out excluding files to get a green run. Reformatting another student's files by hand isn't a good fix either.

- [x] `git pull --no-rebase origin main` merges cleanly, with your notebook changes still in place
- [x] `npm run check` passes on the skeleton

## The design

### How the pieces fit

```
dashboard (React, :5173) --/api--> backend (FastAPI, :8000) <--HTTP-- agent (uv run -m agent)
                                           |
                                SQLite, seeded from data/
```

The backend is the only part that touches the data. The dashboard and the agent both go through its API. That's the only way the agent reaches claims and its instructions, as TECH_STACK.md requires.

### Claim states

| Status | Shown as | Meaning | How a claim gets there |
|---|---|---|---|
| `waiting` | Waiting | In the queue | The seed (`open` in `data/claims.json`) |
| `in_progress` | In progress | The agent is working on it | The agent's run starts it |
| `waiting_for_sign_off` | Waiting for sign-off | Approved with a payout over $1,000; payment blocked | The agent records such an approval |
| `decided` | Decided | Nothing left for the agent to do | A decline or referral, an approval of $1,000 or less, or a handler's sign-off |

A referral is a decision, so a referred claim is decided. An approval of $1,000 or less is decided as soon as the agent records it. The agent then pays it, and the claim page shows whether it has been paid.

### The $1,000 rule lives in the backend

Recording a decision and paying are separate operations, as TECH_STACK.md says. One function in the backend makes every payment, and it refuses when:

- the claim isn't approved, or is already paid
- the amount isn't the approved payout, so a $1,500 approval can't go out as two $750 payments
- the payout is over the limit and no handler has signed off: 403, "A payout over $1,000.00 needs a handler's sign-off"

The agent's `pay_claim` and the handler's sign-off both go through this function, so there's no second way to pay. The limit comes from `payout_approval_limit` in `data/company.json`. Only a payout over the limit needs sign-off, so exactly $1,000.00 goes straight through.

The rule goes in the backend rather than the prompt because the spec says the system must block the payment "even if the agent tries to pay". A model can ignore its instructions, but it can't get around the API. When the backend refuses, the agent's tool hands the refusal back to the model as text. I checked that this is needed: in LangChain 1.4.2, a tool that raises an error ends the whole run.

### The API

| Operation | `operation_id` | Used by |
|---|---|---|
| `GET /api/health` | `health` | already there |
| `GET /api/claims` | `list_claims` | dashboard, command line |
| `GET /api/claims/{claim_id}` | `get_claim` | agent, dashboard |
| `GET /api/policies/{policy_id}` | `get_policy` | agent, dashboard |
| `GET /api/customers/{customer_id}/claim-history` | `get_claim_history` | agent, dashboard |
| `GET /api/policy-wording` | `get_policy_wording` | agent |
| `GET /api/instructions` | `get_instructions` | agent, dashboard |
| `GET /api/handlers` | `list_handlers` | dashboard |
| `POST /api/claims/{claim_id}/start` | `start_claim` | the agent's run |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | agent |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | agent |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | dashboard |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | dashboard |
| `POST /api/claims/{claim_id}/steps` | `add_step` | the agent's run |

- Every operation has a one-line docstring and no optional inputs. Every field in a request body is required, so a decline sends a payout of 0.
- A decision is `decision` (approve, decline or refer), `payout`, `reason` (two or three sentences) and `policy_section` (such as "Section 3, Trip Delay"). A decline or referral must have a payout of 0.
- Errors: 404 for an unknown id, 409 for a claim in the wrong state, 403 for a blocked payment, 422 for bad input.
- The claim history is the customer's name, the date they became a customer and their earlier claims. `customers.json` is personal data, and nothing in the pilot needs contact details, dates of birth or addresses, so no operation returns them.
- The steps have their own operations, so `get_claim` never feeds the agent its own transcript.

### Data

- SQLite through Python's built-in `sqlite3`. SQLAlchemy isn't installed, and five tables don't need an ORM.
- Tables: `claims` (the claim with its status, decision, sign-off and payment), `policies`, `customers` and `handlers` (each record kept as its JSON, keyed by id), and `steps`.
- The backend reads the policy wording and the company settings from `data/`, and the agent's instructions from `backend/instructions.md`.
- `uv run -m backend.seed` rebuilds the database from `data/` and resets the queue. The backend also seeds itself if it starts and finds no database, so `npm run dev` works on a fresh clone.
- The database is `backend/undercover.db`, which `.gitignore` already covers as `*.db`. The `UNDERCOVER_DB` environment variable points the tests and the end-to-end run at their own files.
- The seed reads only the files it names. It never loads `data/evals/` or `data/security/`.
- Amounts are in dollars, rounded to cents when recorded.

### The agent

- `run(claim_id, thread_id)` marks the claim as started, fetches the instructions from the API, builds the agent with `create_agent` and six tools, and streams its run. Each model message, tool call and tool result is posted as a step, so the dashboard can show the run as it happens. `run` returns the agent's final reply.
- Tools: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. Each makes one call to the API.
- If a run fails, for example because the model provider returns an error, the run posts an `error` step and raises the error again. The claim stays in progress, and `uv run -m agent CLM-1001` runs it again.
- The instructions tell the agent to:
  - read the claim, the policy, the claim history and the policy wording
  - check the claim against the wording: the trip dates, the plan's limits and waiting periods, add-ons, exclusions, the documents each benefit needs and the 90-day filing window
  - work out the payout as section 10 describes
  - record the decision with its reason and policy section, then pay it if it's an approval. A refusal that needs a handler's sign-off is expected, and the agent stops there
  - refer a claim when a document the benefit needs is missing (section 11), or when the documents don't support the story and a person needs to judge it

  The instructions draw on the policy wording alone, since the spec leaves the claims manual for later.
- The thread id tags the run's steps. Nothing else uses it yet.
- The model stays as the skeleton has it: `openai/gpt-6-luna` at low reasoning effort, or the model in `MODEL_NAME`.
- `uv run -m agent` works every waiting claim in queue order, one at a time, and prints each claim's decision and payout. `uv run -m agent CLM-1001` works one claim. Both need the backend running.

### The dashboard

- Three pages: the queue (`/`), a claim (`/claims/CLM-1001`) and the agent's instructions (`/instructions`). A few lines of our own handle the routing, since three routes don't need a routing library.
- Pages poll the API every 2 seconds, so statuses and steps update while the agent works. Polling is the simplest approach that works for three handlers and one queue. Streaming would add a second kind of connection to build and test.
- There's no sign-in in the pilot, so to sign off, a handler picks their name and clicks "Sign off and pay".
- The look follows BRAND.md:
  - Instrument Sans and Instrument Serif, with JetBrains Mono for ids and money
  - light and dark mode from the system setting, and rounded panels with no outlines
  - statuses: Waiting in Cerulean, In progress in Marigold, Waiting for sign-off in Coral, Decided in Sea Green
  - decisions: approve in Sea Green, refer in Marigold, decline in Coral. Raspberry marks errors and blocked payments
  - money shown as $1,250.00

### Testing

- Python: every test gets a fresh database in a temporary folder. The agent's tests use a stub model and run the real backend in the same process, as the skeleton's tests do, so the payment rule is tested through the agent's own tools.
- Dashboard: vitest, with the API mocked.
- End to end: Playwright starts its own backend on port 8001, with a database seeded fresh for each run, and its own dashboard on port 5174. The tests never touch your data, and they can run while `npm run dev` is up. Where a test needs the agent, it makes the agent's API calls itself, so no test calls a model.
- The plan runs the real model twice: on one claim in Phase 3, and on the whole queue in Phase 6. On GPT-6 Luna, the two together should cost a few cents.

## Phase 1: The backend's records

Builds the database, the seed and the operations that read records: `backend/db.py`, `backend/seed.py`, and the read routes with their Pydantic models in `backend/main.py`.

- [x] `uv run -m backend.seed` reports 25 claims, 50 policies, 49 customers and 3 handlers
- [x] `GET /api/claims` returns the 25 claims in queue order, CLM-1001 to CLM-1025, all `waiting`, each with the customer's name
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents, `amount_claimed` of 420.0, status `waiting` and no decision
- [x] `GET /api/policies/POL-2001` returns the Premium plan, the trip from 2026-06-10 to 2026-06-18 and a trip cost of 3100.0
- [x] `GET /api/customers/CUS-3001/claim-history` returns Maya Patel with one earlier claim, CLM-0412, and no email, phone, address or date of birth
- [x] `GET /api/policy-wording` returns the text of `data/policy_wording.md`
- [x] `GET /api/handlers` returns the 3 handlers
- [x] An unknown claim, policy or customer returns 404
- [x] A test reads `/openapi.json` and confirms every operation has an `operation_id`, a one-line description and no optional inputs
- [x] With `backend/undercover.db` deleted, starting the backend seeds a new one
- [x] `grep -rnE "evals|data/security" backend agent` finds nothing
- [x] `npm run check` passes

## Phase 2: Decisions, sign-off and the payment rule

Builds the operations that change a claim (`start_claim`, `record_decision`, `pay_claim` and `sign_off_claim`), the single payment function behind them, and the steps (`add_step` and `list_steps`).

- [x] `start_claim` moves a waiting claim to `in_progress`, accepts a claim already in progress (to run it again), and returns 409 for a decided claim
- [x] `record_decision` returns 409 for a claim that hasn't been started or already has a decision
- [x] A decline with a payout of 0 is `decided`. A decline with a payout of 50 returns 422
- [x] An approval of $420.00 is `decided`, and `pay_claim` with 420.00 records the payment and when it was made
- [x] An approval of $1,500.00 is `waiting_for_sign_off`. `pay_claim` with 1500.00 returns 403 with the sign-off message, and the claim is unchanged, with no payment
- [x] An approval of exactly $1,000.00 is `decided` and can be paid
- [x] `pay_claim` returns 409 for an amount other than the payout (so $1,500.00 can't go out as two payments of $750.00), for a second payment, and for a declined, referred or unstarted claim
- [x] Signing off a $1,500.00 approval as HND-01 makes the claim `decided`, records Dana Whitfield's sign-off and pays $1,500.00. An unknown handler returns 404, and a claim that isn't waiting for sign-off returns 409
- [x] Steps come back in the order they were added, each with its thread id, kind, title, detail and time, and `get_claim` contains no steps
- [x] Against the running backend, API calls take CLM-1002 through an approval of $1,150.00, a blocked payment (403), a sign-off and a payment. Then `uv run -m backend.seed` puts it back to `waiting`
- [x] `npm run check` passes, with coverage at 80% or more

## Phase 3: The UnderCover Agent

Builds the agent's instructions (`backend/instructions.md` and `get_instructions`), its tools (`agent/tools.py`), the run (`agent/main.py`) and the command line (`agent/__main__.py`). Adds the agent commands to `docs/STATUS.md`.

- [x] A stub-model test works a $420.00 claim through the six tools. The claim is decided and paid, the steps are recorded in order (each tool call, its result, then the final message), and `run` returns the final reply
- [x] A stub-model test approves $1,500.00 and then calls `pay_claim` anyway. The model gets the 403 refusal as the tool's result, the run finishes without an error, and the claim is waiting for sign-off, with no payment
- [x] A stub-model test fails partway through. An `error` step is recorded, the error is raised, the claim stays in progress, and a second run works it
- [x] A test confirms the agent's system prompt is exactly what `GET /api/instructions` returns
- [x] Tests of the command line: with no argument, it works the waiting claims in queue order and skips the rest. With a claim id, it works that claim
- [x] Outside its tests, `agent/` doesn't import `backend` or `sqlite3` and doesn't read `data/`
- [x] With the backend running, `uv run -m agent CLM-1001` finishes on the real model, and the claim shows a decision, a payout, a reason of two or three sentences, a policy section and its steps. I'll report what the agent decided. By my reading of section 3 it should approve $420.00, but one claim's result doesn't pass or fail the build
- [x] `uv run -m backend.seed` resets the queue afterwards
- [x] `npm run check` passes

## Phase 4: The dashboard and the queue

Builds the dashboard's foundation:

- the fonts in `index.html`, and the brand's styles with light and dark mode
- a typed API client, the router, a polling hook, and the page layout with its navigation
- the queue page and the instructions page

It also gives the end-to-end tests their own servers: the dashboard's API proxy reads `BACKEND_URL`, and `playwright.config.ts` starts a freshly seeded backend on port 8001 and a dashboard on port 5174. New queue tests replace the health test.

- [x] vitest: the queue lists claims in order with their status, decision and payout (such as $1,150.00), shows how many claims are in each status, and fetches again after 2 seconds
- [x] vitest: clicking a claim goes to its page, and the back button returns to the queue
- [x] Playwright: the queue shows 25 claims, from CLM-1001 to CLM-1025, and "Waiting 25"
- [x] Playwright: when the test starts a claim through the API, its row changes to "In progress" without a reload
- [x] Playwright: the instructions page shows the text that `GET /api/instructions` returns, with no control on the page to change it
- [x] `npm run e2e` passes while `npm run dev` is running, and the claims on port 8000 are unchanged afterwards
- [x] In the browser, through the Playwright MCP server: in light mode the queue has the `#F0F4F5` background, Instrument Sans and the brand's status colors, and in dark mode the background is `#04232E`. No panel has an outline or a border on one edge
- [x] `npm run check` passes

## Phase 5: The claim page

Builds the claim page, with these parts:

- the claim in full: the story, the incident, the items with their total, and the documents
- the policy: the plan, add-ons, trip, trip cost and travelers
- the customer's claim history
- the decision: decision, payout, reason, policy section, payment and sign-off
- the sign-off form, for a claim waiting for sign-off
- the agent's steps, refreshed every 2 seconds. Steps are numbered, tool calls show their inputs, results stay folded away until opened, and errors show in Raspberry

- [ ] vitest: each part of the page renders from mocked data. Signing off sends the chosen handler and refreshes the page. A refusal from the backend is shown. A claim with no steps says the agent hasn't worked it yet, and an unknown claim says so
- [ ] Playwright: CLM-1001 shows its story, 3 items totaling $420.00, 4 documents, policy POL-2001 on the Premium plan, and the earlier claim CLM-0412
- [ ] Playwright: with the page open, steps that the test adds through the API appear in order without a reload
- [ ] Playwright: the test approves CLM-1003 at $1,500.00 and tries to pay it through the API (403). The page shows "Waiting for sign-off" and that the payment is blocked. Choosing Dana Whitfield and clicking "Sign off and pay" makes the claim Decided, paid $1,500.00 and signed off by Dana Whitfield
- [ ] In the browser, through the Playwright MCP server: with CLM-1002's page open, `uv run -m agent CLM-1002` on the real model shows the claim In progress, then steps arriving as the agent works, then the decision
- [ ] `npm run check` passes

## Phase 6: End to end

Builds a Playwright test of a handler's whole journey: the queue, a claim, a sign-off, then back to the queue with the counts updated. Then it runs the whole queue on the real model, checks the result, and finishes `docs/STATUS.md`. The agent's decisions stay in the database afterwards for you to browse, and `uv run -m backend.seed` resets the queue.

- [ ] Playwright: the journey test passes
- [ ] After `uv run -m backend.seed`, `uv run -m agent` works all 25 claims in queue order and prints a line for each
- [ ] Afterwards, no claim is waiting or in progress, and every claim has a decision, a reason and a policy section. Every approval over $1,000 is waiting for sign-off and unpaid, every approval of $1,000 or less is paid, and every decline and referral has a payout of 0
- [ ] In the browser, through the Playwright MCP server: the queue's counts match the API, and signing off a claim that's waiting for sign-off makes it Decided and paid
- [ ] `docs/STATUS.md` says what's built and gives every command: `npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001` and `npm run check`
- [ ] `npm run check` passes, and I report its results

## Not in this plan

These are the spec's "Not for now": the claims manual, sign-in, real payments and messages to customers. Also out of scope:

- Scoring the agent against `data/evals/`. The spec keeps those decisions from the agent, and PROCESS.md says not to open them unless asked. If you'd like a score for the pilot, ask and I'll add it as its own step.
- Editing the instructions from the dashboard. The spec asks for them read only.
