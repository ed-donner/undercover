# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md` on the stack in `docs/TECH_STACK.md`: a FastAPI and SQLite backend that holds the queue and enforces the rules, the UnderCover Agent that decides claims through that backend's API, and a React dashboard where handlers watch the queue, read decisions and sign off large payouts.

## The approach

**The backend owns the rules.** The $1,000 sign-off rule, the claim's status and the payment are all decided in the backend. The agent can only ask. If it tries to pay $3,800 before a handler signs off, the backend refuses. That is the only way to make "the system must block the payment even if the agent tries" true, because a rule written only in the prompt can be ignored by the model.

**The agent sees only what a handler would, through the API.** Its tools are thin wrappers around backend operations: read the claim, the policy, the claim history and the policy wording, record a decision, pay. It reads its instructions from the backend too. The customer's address, phone and date of birth stay out of its view, because it doesn't need them to decide a claim. `data/evals/` is never loaded by the backend, so there is no route by which the agent could reach the answers.

**The runner, not the model, records progress.** The code that runs the agent marks the claim as started and posts each step to the backend as the agent works. The model can't skip or invent steps, and the dashboard can show progress by polling.

**SQLite records stored mostly as JSON.** Claims, policies and customers are nested (items, documents, travelers, earlier claims). Each is stored as its JSON record next to its key, so seeding is a straight copy of `data/`. What changes during the pilot (status, decision, sign-off, payment, steps) gets real columns, so the rules are plain code over plain columns. It uses Python's built-in `sqlite3`, with no ORM.

### Claim statuses

| Status | Label | Means | Color |
|---|---|---|---|
| `waiting` | Waiting | In the queue, not started | Cerulean |
| `in_progress` | In progress | The agent is working on it | Marigold |
| `awaiting_sign_off` | Waiting for sign-off | Approved over $1,000, payment held | Coral |
| `decided` | Decided | Declined, referred, or approved and paid | Sea Green |

The rules:

- `start_claim` moves `waiting` to `in_progress`. It also accepts `in_progress`, so a run that crashed can be run again.
- A decline or refer moves the claim to `decided`.
- An approve up to $1,000 stays `in_progress` until it's paid, then it's `decided`.
- An approve over $1,000 moves to `awaiting_sign_off`. Paying it is refused until a handler signs off. Sign-off releases the payment and moves it to `decided`.

### The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. Errors come back as `{"detail": "..."}` in plain English, so the agent can read why something was refused.

| Method and path | `operation_id` | Used by |
|---|---|---|
| `GET /api/health` | `health` | dashboard, tests |
| `GET /api/claims` | `list_claims` | dashboard, agent CLI |
| `GET /api/claims/{claim_id}` | `get_claim` | dashboard, agent |
| `GET /api/policies/{policy_id}` | `get_policy` | dashboard, agent. The policy with its plan's limits and add-on details |
| `GET /api/customers/{customer_id}/claims` | `get_claim_history` | dashboard, agent. Earlier claims only, no contact details |
| `GET /api/policy-wording` | `get_policy_wording` | agent |
| `GET /api/instructions` | `get_instructions` | dashboard (read only), agent runner |
| `GET /api/handlers` | `list_handlers` | dashboard (sign-off picker) |
| `POST /api/claims/{claim_id}/start` | `start_claim` | agent runner. Body: `thread_id` |
| `POST /api/claims/{claim_id}/steps` | `record_step` | agent runner. Body: `kind`, `text` |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | dashboard. Steps of the latest run |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | agent. Body: `decision`, `payout`, `reason`, `policy_section` |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | agent. Body: `amount` |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off` | dashboard. Body: `handler_id` |

`pay_claim` refuses with 409 if the claim has no approve decision or is already paid, with 400 if the amount differs from the approved payout, and with 403 if the payout is over the limit and nobody has signed off. "No real payments" means a payment is a recorded amount and time.

### Layout

```
backend/
  main.py            the app and its routes
  db.py              the connection, the schema and seeding from data/
  seed.py            `uv run -m backend.seed` rebuilds the database from data/
  instructions.md    the agent's instructions, served read only
agent/
  main.py            run(claim_id, thread_id), the model and the step recorder
  tools.py           the agent's tools, each one backend call
  __main__.py        `uv run -m agent` and `uv run -m agent CLM-1001`
dashboard/src/
  api.ts             typed calls to the backend
  App.tsx            layout, navigation and hash routes
  Queue.tsx, ClaimPage.tsx, Steps.tsx, SignOff.tsx, Instructions.tsx
  format.ts, styles.css
e2e/                 Playwright tests against their own backend and database
```

The database is `undercover.db` at the repo root, or the path in `UNDERCOVER_DB`. It's created and seeded when the backend starts if it doesn't exist yet. `*.db` is already in `.gitignore`.

---

> Browser checks: the Playwright MCP server needs Google Chrome, which isn't installed on this machine, so the browser checks run with the project's own Playwright and Chromium instead (screenshots, fonts, colors and console errors).

## Phase 1: The backend's records and read API

Builds the database, seeds it from `data/` and serves everything the agent and the dashboard read.

- `db.py` creates the tables `claims`, `policies`, `customers`, `handlers`, `plans` and `steps`, and seeds them from `claims.json`, `policies.json`, `customers.json`, `handlers.json` and `plans.json`. Each claim keeps its queue position, and the seeded status `open` becomes `waiting`. The approval limit comes from `company.json`.
- It never reads `data/evals/` or `data/security/`.
- The read operations: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `get_instructions` and `list_handlers`. Unknown ids return 404.
- `instructions.md` holds the agent's first instructions. Phase 3 fills it in.
- Tests use a fresh database in a temporary folder.

Success criteria:

- [x] `uv run pytest backend` passes, with tests for every read operation and each 404
- [x] A test seeds the database and finds exactly the 25 claims of `data/claims.json`, in order, all `waiting`, and no claim from `data/evals/` or `data/security/`
- [x] A test checks that no file in `backend/` or `agent/`, other than tests, refers to `data/evals`
- [x] `uv run -m backend.seed` rebuilds `undercover.db` and prints the number of claims, policies and customers
- [x] With the backend running, `curl http://127.0.0.1:8000/api/claims` returns 25 claims starting with `CLM-1001`, each with its status, type, customer name, date submitted and amount claimed
- [x] `curl http://127.0.0.1:8000/api/policies/POL-2001` returns the policy with the Premium plan's limits and deductible
- [x] `curl http://127.0.0.1:8000/api/customers/CUS-3001/claims` returns `CLM-0412` and no email, phone, address or date of birth
- [x] `curl http://127.0.0.1:8000/api/claims/CLM-9999` returns 404 with a `detail`
- [x] `http://127.0.0.1:8000/openapi.json` shows an `operation_id` and a one-line description for every operation, and no optional inputs
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 2: Decisions, payments and the sign-off rule

Adds the write operations and the status rules above.

- `start_claim` records the run's `thread_id` and moves the claim to `in_progress`. It returns 409 for a claim that's `awaiting_sign_off` or `decided`.
- `record_step` and `list_steps` store and return the steps of the claim's latest run, in order.
- `record_decision` accepts `approve`, `decline` or `refer`, a payout, a reason and the policy section. It returns 409 unless the claim is `in_progress`, and 400 if a decline or refer has a payout other than $0.
- `pay_claim` and `sign_off` enforce the payment rules. `sign_off` needs a handler from `handlers.json` who can approve over the limit (404 for an unknown handler) and a claim that's `awaiting_sign_off` (409 otherwise).

Success criteria:

- [x] `uv run pytest backend` passes, with a test for each status change in the table and each refusal listed above
- [x] A test approves a $3,800 payout, calls `pay_claim` for $3,800 and gets 403 with a detail that says a handler must sign off, and the claim stays `awaiting_sign_off` with no payment
- [x] A test signs off that claim as `HND-01` and finds it `decided`, paid $3,800, signed off by Dana Whitfield
- [x] A test pays exactly $1,000.00 without sign-off and succeeds
- [x] A test checks that a second payment, or a payment for the wrong amount, is refused
- [x] Driven by `curl` against the running backend: start `CLM-1001`, record a step, approve it for a payout under $1,000, pay it; `GET /api/claims/CLM-1001` shows `decided` with the decision, reason, section and payment
- [x] `npm run check:python` passes

## Phase 3: The UnderCover Agent

Replaces the hello-world agent with one that works a claim end to end.

- `tools.py`: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`, each one backend call. A 4xx response goes back to the model as its `detail`, so it learns that a payment is waiting for sign-off. Anything else raises.
- `instructions.md`: work the claim as a handler would. Read the claim, the policy, the history and the wording. Decide only from the policy wording. Work out the payout with section 10 of the wording: eligible amounts, then what a carrier paid, then the deductible, then the benefit maximum. Refer a claim when it needs judgment or a missing document. Record the decision with a reason of two or three sentences and the section it rests on. Then, for an approval, pay the payout. If payment is refused for sign-off, stop: the claim waits for a handler.
- `run(claim_id, thread_id)`: fetches the instructions from the backend, calls `start_claim`, builds the agent with `create_agent` on the model in `MODEL_NAME` (default `openai/gpt-6-luna`, low reasoning effort), and streams it. Each tool call becomes a step with a plain label, such as "Reading the policy wording" or "Paying $420.00". Each refusal and the final reply become steps too. It returns the final reply.
- `__main__.py`: `uv run -m agent CLM-1001` works one claim. `uv run -m agent` works every `waiting` claim in queue order. Each prints one line per claim with its decision and payout, and each run gets a new thread id.

Success criteria:

- [x] `uv run pytest agent` passes with a stub model and the backend's test client, never a real model
- [x] A stub run approves a claim under $1,000 and pays it; the claim ends `decided` and paid, with its steps recorded in order
- [x] A stub run approves a claim over $1,000 and then tries to pay; the payment is refused, the refusal is a recorded step, and the claim ends `awaiting_sign_off` unpaid
- [x] A stub run declines a claim; it ends `decided` with no payment
- [x] A test of the CLI with the queue works only `waiting` claims, in order
- [x] A test checks that the tools are exactly the six listed and that the system prompt comes from `GET /api/instructions`
- [x] With the backend running on a fresh database, a real run of `uv run -m agent CLM-1001` (this costs a little API spend) prints a decision, and `GET /api/claims/CLM-1001` shows that decision with a reason and a policy section, and its steps
- [x] `npm run check:python` passes

## Phase 4: The dashboard's queue and instructions

Replaces the health page with the dashboard's frame, the queue and the instructions, in the brand.

- `index.html` loads Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts. `styles.css` sets the brand colors and surfaces, with light and dark mode from the system setting and rounded panels with no outline. Claim ids and amounts are in JetBrains Mono.
- Hash routes keep it to one page with no router dependency: `#/` for the queue, `#/claims/CLM-1001` for a claim (Phase 5) and `#/instructions`.
- The queue: four tiles with the count in each status, then the claims in queue order with id, type, customer, date submitted, amount claimed, status pill, decision and payout. A row opens the claim. The queue refreshes every few seconds, so it changes as the agent works.
- The instructions page shows the agent's instructions read only, with no way to edit them.
- `api.ts` holds the types for every response, with no `any`. `format.ts` formats money as `$1,250.00`.
- The e2e tests get their own backend on port 8001 and their own fresh database, plus their own Vite on port 5174, so they never touch the development data. `vite.config.ts` reads the backend port from `BACKEND_PORT`, default 8000.

Success criteria:

- [x] Vitest tests, with a stubbed `fetch`, cover the queue (rows, counts, pills, money format), the instructions page and the routes
- [x] An e2e test opens the queue, sees 25 claims starting with `CLM-1001` and 25 Waiting, and opens the instructions page
- [x] In the browser through the Playwright MCP server, at `http://localhost:5173`: the queue shows all 25 claims with Cerulean "Waiting" pills, the brand fonts are used, and a screenshot in light mode and one in dark mode both match the brand
- [x] `npm run check:ts` and `npm run e2e` pass

## Phase 5: A claim in full, live steps and sign-off

Adds the claim page.

- The claim page shows the status pill, type, dates, location and amount claimed. Then come the agent's decision (approve, decline or refer, the payout, the reason and the policy section) and the payment state: paid, waiting for sign-off, or none. Below those are the agent's steps, the customer's story, the items, every document, the policy (plan, add-ons, trip dates, travelers) and the claim history.
- The steps panel polls `list_steps` while the claim is `in_progress`, so a handler watches the agent work step by step.
- When the claim is `awaiting_sign_off`, a sign-off panel lets the handler choose their name and sign off. The payment and the new status show straight away. There is no sign-in, as the spec says.

Success criteria:

- [x] Vitest tests cover a waiting claim, an in-progress claim with steps, a decided claim, a paid claim and the sign-off flow, including a refused sign-off
- [x] An e2e test drives `CLM-1001` through the API as the agent would (start, steps, decline) and sees the decision, reason, section and steps on its page
- [x] An e2e test approves `CLM-1003` for $3,800 through the API, has its payment refused, signs it off as Dana Whitfield in the dashboard, and sees it Decided and paid $3,800.00
- [x] In the browser through the Playwright MCP server: while a real `uv run -m agent CLM-1002` runs, the claim page shows the steps appear one by one, then the decision. If it's approved over $1,000, signing off in the page pays it
- [x] `npm run check:ts` and `npm run e2e` pass

## Phase 6: The whole queue, docs and the final check

Runs the pilot end to end and leaves it documented.

- Reset the development database and work the whole queue with the real model.
- Update `docs/STATUS.md` with what's built and every command: `npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001` and `npm run check`.
- Keep the README short.

Success criteria:

- [x] `uv run -m backend.seed`, then `uv run -m agent` (this works 25 claims with the real model, a small API spend), prints a decision for each of the 25 claims
- [x] Afterwards no claim is `waiting` or `in_progress`. Every claim approved over $1,000 is `awaiting_sign_off` with no payment, and every other approval is paid
- [x] In the browser through the Playwright MCP server: the queue's tiles add up to 25, and opening a decided claim, a referred claim and one waiting for sign-off shows each in full
- [x] `docs/STATUS.md` lists what's built and the commands above
- [x] `npm run check` passes: ruff, pyright, pytest at 80% or more, ESLint, Prettier, tsc, vitest at 80% or more, and Playwright

## Not in this plan

- Scoring the agent against the handlers' decisions in `data/evals/`. The spec keeps them for checking the agent's work, and PROCESS says not to open them unless asked. Evaluations come in a later build, and nothing here reads them.
- The claims manual, sign-in, real payments and messages to customers, as the spec says.
- A button in the dashboard to run the agent. The pilot runs it from the command line.
