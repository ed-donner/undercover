# Plan: the claims pilot

Builds `docs/SPEC.md` on the skeleton in `docs/STATUS.md`, to the standards in `docs/CODE_STANDARDS.md` and the process in `docs/PROCESS.md`. No code is written until the plan is approved.

## What we are building

- **Backend**: FastAPI and SQLite. Holds the queue, each claim's status, the agent's decision, the step log and the payment. Enforces the $1,000 rule.
- **Agent**: reads a claim through the backend's API, decides, pays, and logs each step. `uv run -m agent` works every waiting claim in queue order; `uv run -m agent CLM-1001` works one.
- **Dashboard**: the queue, each claim in full with the agent's reasons and live steps, the agent's instructions (read only), and a sign-off button for payouts over $1,000.
- **e2e**: Playwright tests of the dashboard against a throwaway backend.

## Decisions I made, for your review

1. **Standard-library `sqlite3`, no ORM.** One small `db.py`. The tables are few and simple, and `sqlalchemy` would only add code.
2. **Records are seeded into SQLite on first start** from `data/claims.json`, `policies.json`, `customers.json` and `handlers.json`. Claims start as `waiting` (the file says `open`). A reset command deletes the database so it reseeds. `data/evals/`, `data/security/` and `claims_manual.md` are never loaded or served, so the agent cannot reach them.
3. **The policy wording and the agent's instructions are served from files**, `data/policy_wording.md` and a new `data/instructions.md`. I chose `data/` because the backend owns what it serves and the agent only reads it through the API, as the tech stack requires. Editing the file takes effect on the next request.
4. **The agent gets the customer's claim history only, not the customer record.** Address, phone and date of birth are personal data the decision does not need.
5. **Steps are logged by a LangChain callback, not by the model.** Every tool call is posted to the backend automatically, so the step log is accurate whatever the model does. The log is what the dashboard shows "while it works".
6. **The $1,000 rule is enforced in the backend.** `pay_claim` refuses an amount over the limit until a handler has signed off, so a misbehaving agent cannot pay. Sign-off also releases the payment, so approving over $1,000 needs no second agent run. Exactly $1,000 does not need sign-off ("over $1,000").
7. **Statuses**: `waiting`, `in_progress`, `waiting_for_sign_off`, `decided`. An approval over the limit is `waiting_for_sign_off`; every other decision, including a referral, is `decided`. A claim can only be started from `waiting`, so two runs cannot work the same claim.
8. **No new dependencies.** The dashboard has three views, so it uses a hash route in a few lines instead of a router library. Fonts load from Google Fonts in `index.html`.
9. **Payouts are worked out by the model**, as in the lectures. The instructions show the calculation in the wording's section 10. A calculator tool belongs to the harness build, not the pilot.

## Backend API

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| operation_id | Route | What it does |
|---|---|---|
| `health` | `GET /api/health` | exists |
| `list_claims` | `GET /api/claims` | the queue in claim order, with status, decision and payout |
| `get_claim` | `GET /api/claims/{claim_id}` | one claim in full, with status, decision, payment and sign-off |
| `get_policy` | `GET /api/policies/{policy_id}` | a policy record |
| `get_claim_history` | `GET /api/customers/{customer_id}/claims` | the customer's earlier claims only |
| `get_policy_wording` | `GET /api/policy-wording` | the wording, as text |
| `get_instructions` | `GET /api/instructions` | the agent's instructions, as text |
| `list_handlers` | `GET /api/handlers` | the three handlers |
| `start_claim` | `POST /api/claims/{claim_id}/start` | `waiting` to `in_progress`, else 409 |
| `add_step` | `POST /api/claims/{claim_id}/steps` | adds a step, body `{text}` |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | the steps so far, oldest first |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | body `{decision, payout, reason, policy_section}`; payout is 0 unless approving |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | body `{amount}`; must equal the approved payout; blocked over the limit until signed off |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | body `{handler_id}`; records the sign-off and releases the payment |

## Phase 1: backend data and read API

Builds the database, the seed and every read operation. Everything else stands on this, and it can be checked with plain HTTP calls.

- `backend/db.py`: connection, schema, seed on first start, reset (`uv run -m backend.db reset`). Database file at `backend/undercover.db`, gitignored, path overridable by `UNDERCOVER_DB` so tests and e2e get their own.
- Read routes from the table above, with pydantic response models.
- `data/instructions.md` as a placeholder, written properly in phase 3.

Success criteria:

- [x] `uv run pytest -q backend` passes with tests for every read route, using a temporary database
- [x] `GET /api/claims` returns 25 claims in claim order, all `waiting`
- [x] `GET /api/claims/CLM-1001` returns the story, items and documents; an unknown id returns 404
- [x] `GET /api/customers/CUS-3001/claims` returns only the earlier claims, with no name, address or phone
- [x] A test proves no route returns text from `claims_manual.md` or anything from `data/evals/` or `data/security/`, and no backend code opens those paths
- [x] `uv run -m backend.db reset` deletes the database and the next start reseeds it
- [x] `/openapi.json` shows every operation has an `operation_id`, a one-line description and no optional inputs (a test checks this)

## Phase 2: workflow and the $1,000 rule

Builds the write operations. The rule is enforced here, in the backend, because the spec says it must hold even if the agent tries to pay.

- `start_claim`, `add_step`, `list_steps`, `decide_claim`, `pay_claim`, `sign_off_claim` and their status changes, as in decision 7.
- Rejections: deciding a claim that is not `in_progress`, a payout on a decline or referral, a payment that is not the approved payout, a second payment, and a sign-off by an unknown handler or on a claim that does not need one.
- The limit comes from `data/company.json` (`payout_approval_limit`), not a constant.

Success criteria:

- [x] `uv run pytest -q backend` passes, with a test for each status change and each rejection above
- [x] Approve $420 then pay $420: the claim is `decided` and paid
- [x] Approve $1,250 and the claim becomes `waiting_for_sign_off`; `pay_claim` for $1,250 returns 409 and nothing is paid
- [x] Approve exactly $1,000: `decided`, and `pay_claim` succeeds without sign-off
- [x] Sign off $1,250 as HND-01: the claim becomes `decided`, is paid $1,250, and shows who signed off and when
- [x] Decline and refer end `decided`, payout 0, and `pay_claim` on them is refused
- [x] Starting a claim twice returns 409 the second time
- [x] Steps come back oldest first, each with a timestamp
- [x] With `uv run -m uvicorn backend.main:app`, the same sequence works by `curl` against a real server (shown in the phase's commit message or STATUS)

## Phase 3: the agent

Builds the UnderCover Agent on the backend's API: its instructions, tools, step logging and command line.

- `data/instructions.md`: who the agent is, how to work a claim (read the claim, its policy, the claim history and the wording; check the dates, plan, add-ons, limits and exclusions; work out the payout by section 10), when to approve, decline or refer (refer when the wording does not settle it or a needed document is missing), the two-to-three sentence reason with its policy section, and to pay an approved claim only up to the limit. It states the $1,000 rule but does not rely on it. It does not mention the claims manual or any answer key.
- `agent/main.py`: tools `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim`, `pay_claim`, each a thin call to the backend. `run(claim_id, thread_id, llm=None)` starts the claim, fetches the instructions from the API as the system prompt, attaches the step-logging callback, and runs. The skeleton's `check_backend` tool goes.
- `agent/__main__.py`: `uv run -m agent` lists `list_claims`, works every `waiting` claim in queue order; `uv run -m agent CLM-1001` works one.
- Tests use a stub model, with the backend as a `TestClient` on a temporary database, as the skeleton's agent test does. No test calls a model.

Success criteria:

- [x] `uv run pytest -q agent` passes: a stub model that reads a claim, decides and pays leaves the claim `decided` and paid, with one step per tool call
- [x] A stub model that approves $1,250 and tries `pay_claim` is blocked: the claim ends `waiting_for_sign_off` and unpaid
- [x] A test shows the system prompt is the text from `GET /api/instructions`
- [x] A test shows the tools can only call backend routes (no file reads, no `data/` paths) and that `data/instructions.md` does not mention `evals`
- [x] `uv run -m agent CLM-1001` with the stub model patched in (a test of the `__main__` function) works one claim; with no argument it works the waiting claims in order and skips any that are not `waiting`
- [x] `uv run ruff check`, `uv run ruff format --check` and `pyright` are clean
- [ ] With your go-ahead (it spends API credit): `uv run -m agent CLM-1001` against the real model leaves CLM-1001 decided with a reason, a policy section and a step log, shown by `GET /api/claims/CLM-1001`

## Phase 4: dashboard, queue and instructions

Builds the shell and the first two screens, in the brand. The queue is the page the team lives in, so it comes before the detail view.

- `dashboard/src/api.ts`: typed `fetch` helpers and response types, strict, no `any`.
- A header with two links (Queue, Instructions) and a hash route, so `#/claims/CLM-1001` opens a claim.
- Queue: a table of claim id, type, summary, amount claimed, status, decision and payout. Four status chips in brand colors (waiting Marigold, in progress Cerulean, waiting for sign-off Coral, decided Sea Green, each with its text color from `docs/BRAND.md`). Refreshes every 3 seconds so progress shows while the agent runs.
- Instructions: the text from `GET /api/instructions`, read only.
- Brand: Instrument Sans, JetBrains Mono for ids and money, light and dark mode from the system setting, rounded panels with no outline, money as `$1,250.00`, plain US English.

Success criteria:

- [x] `npm run check:ts` passes, including vitest at 80% coverage, with tests for the queue, the chips, the money format, the instructions page and the route
- [x] With the dev servers running, the Playwright MCP browser shows the queue with 25 claims, each `Waiting`
- [x] After `curl` starts CLM-1001, the queue shows it `In progress` within 3 seconds without a reload
- [x] The Instructions page shows the text and has no edit control
- [x] A screenshot in light mode and one in dark mode (browser color scheme emulated) use the brand backgrounds `#F0F4F5` and `#04232E`, and the chips are readable
- [x] The panels are rounded with no outline, and there are no one-edge borders or thin lines across the top, as the brand says

## Phase 5: dashboard, claim detail and sign-off

Builds the claim page: the claim in full, the decision and the live steps, and the sign-off that releases a payout over $1,000.

- Claim view: the story, items with amounts, documents as text, the policy (plan, add-ons, trip, travelers) and the earlier claims.
- Decision panel: the decision, payout, reason and policy section, or "No decision yet".
- Steps panel: the log, oldest first, refreshed every 2 seconds while the claim is `in_progress`.
- Sign-off: when the claim is `waiting_for_sign_off`, a handler picker (from `list_handlers`) and a Sign off button that calls `sign_off_claim`. After sign-off the panel shows who signed and the payment.

Success criteria:

- [x] `npm run check:ts` passes at 80% coverage, with tests for each panel and for the sign-off call (fetch stubbed)
- [x] In the Playwright MCP browser, `#/claims/CLM-1001` shows the story, three items, the documents and the policy
- [x] After `curl` adds steps to an `in_progress` claim, they appear on the page within 2 seconds without a reload
- [x] After `curl` records an approval of $1,250, the page shows "Waiting for sign-off", the payout, and the sign-off controls; the payment shows as not made
- [x] Choosing Dana Whitfield and clicking Sign off shows the claim as decided, paid $1,250.00, signed off by Dana Whitfield
- [x] A declined claim shows its reason and policy section and no sign-off controls

## Phase 6: end to end, documents and the final check

Proves the whole pilot works together, and leaves the documents accurate.

- `e2e/`: Playwright tests on their own backend (port 8001) and dashboard, with a throwaway database that `npm run e2e` deletes first through a small `.mjs` script, so the dev data is never touched. Tests prepare claim states with API calls, because no test calls a model.
- The e2e tests: the queue lists all claims; a claim with API-made steps and a decision shows them; the over-$1,000 flow from waiting for sign-off through sign-off to paid; the Instructions page.
- The skeleton's "Backend: up" test goes, because the page no longer shows it.
- `docs/STATUS.md`: what is built, how to run it (`npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.db reset`, `npm run check`), the API table and the known gaps. A short `README.md`.

Success criteria:

- [x] `npm run e2e` passes on a clean checkout and leaves `backend/undercover.db` unchanged
- [x] `npm run check` passes: ruff, pyright and pytest at 80% coverage, ESLint, Prettier, tsc, vitest at 80% coverage, and Playwright
- [x] `docs/STATUS.md` describes the product as built (the root `README.md` is the course's and is left as it is), with every command working as written on Windows and Mac (no `bash`-only syntax in `package.json` scripts)
- [x] The criteria of phases 1 to 5 are ticked in this file
- [x] `git status` is clean and every phase is its own commit, none with `--no-verify`

## Not in this plan

- The claims manual, sign-in, real payments and customer messages, as the spec says.
- Scoring the agent against `data/evals/`. I won't open that folder unless you ask. Once you do, the natural next step is a script that runs the agent over the queue and compares decisions and payouts.
- A calculator tool, prompt-injection checks and a retry for runs that crash. The first belongs to the harness build and the second to security.

## Risks to know about

- A crash mid-run leaves a claim `in_progress`; `uv run -m backend.db reset` clears it by reseeding everything. Say if you'd rather have a "release claim" operation.
- Accuracy depends on the model doing the arithmetic. The phase 3 real-model run shows one claim, not the pilot's accuracy.
