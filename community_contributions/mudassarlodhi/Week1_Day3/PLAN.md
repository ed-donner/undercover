# Plan: the claims pilot

Builds `docs/SPEC.md` on the skeleton in `docs/STATUS.md`: a backend, a dashboard for handlers and the first UnderCover Agent. Six phases, each building on the last. Every phase ends with `npm run check` green and a commit.

## Approach, and why

- **The backend owns all state and rules.** The agent and the dashboard are both clients of its API. This is what lets the system block an over-limit payment even if the agent tries to pay, and it keeps the agent away from the files in `data/`.
- **SQLite through Python's built-in `sqlite3`, no ORM.** The data is small and `sqlalchemy` is not in the default dependencies. The backend seeds the database from `data/` on first start. It reads `claims.json`, `policies.json`, `customers.json`, `handlers.json`, `company.json` and `policy_wording.md`. It never reads `data/evals/`, `data/security/` or `claims_manual.md`. The claims manual is "not for now" in the spec.
- **The agent gets only what it needs, through narrow operations.** It gets the claim, its policy, the customer's claim history (not their address, phone or date of birth), the policy wording and its own instructions. Customer data is personal, so the history operation returns only the previous claims.
- **The agent's instructions are served by the backend.** They live in `backend/instructions.md`. The agent fetches them at the start of each run and the dashboard shows them read-only. One source, so what the team reads is what the agent follows.
- **Steps are logged by the agent's runner, not chosen by the model.** `run` streams the agent and posts each tool call, tool result and final message to the backend as a step. The dashboard polls and shows them live.
- **Statuses.** The data has every claim as `open`. The backend maps that to four states: `waiting`, `in_progress`, `awaiting_sign_off` (approved, payout over $1,000, no sign-off yet) and `decided`.
- **API shape.** Every operation has an `operation_id`, a one-line docstring and no optional inputs: bodies have every field required, and there are no optional query parameters. The dashboard filters the queue itself.

### API

| operation_id | Route | Does |
|---|---|---|
| `list_claims` | `GET /api/claims` | The queue, in claim id order, with status |
| `get_claim` | `GET /api/claims/{claim_id}` | One claim in full, with its decision and payment |
| `get_policy` | `GET /api/claims/{claim_id}/policy` | The policy behind the claim |
| `get_claim_history` | `GET /api/claims/{claim_id}/history` | The customer's earlier claims |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | The agent's steps on the claim |
| `get_policy_wording` | `GET /api/policy-wording` | The policy wording text |
| `get_instructions` | `GET /api/instructions` | The agent's instructions |
| `list_handlers` | `GET /api/handlers` | The three handlers |
| `start_claim` | `POST /api/claims/{claim_id}/start` | `waiting` to `in_progress` |
| `add_step` | `POST /api/claims/{claim_id}/steps` | Log a step |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | Approve, decline or refer, with payout, reason and policy section |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | A handler signs off an over-limit approval |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | Pay the approved amount; blocked until signed off if over $1,000 |
| `reset_data` | `POST /api/reset` | Reseed the database, for the e2e tests and for starting over |
| `npm run seed` | `uv run -m backend.seed` | Delete the database file and rebuild it from `data/` |

## Assumptions to check when you review

1. **Sign-off is a button on the claim page.** The spec says payment waits for a handler's sign-off but doesn't say how a handler gives it. With no sign-in, the handler picks their name from the three handlers. The dashboard then calls `sign_off_claim` and `pay_claim` with the payout, so paying stays its own operation.
2. **The agent pays approved claims itself.** The instructions tell it to call `pay_claim` after approving. For a payout over $1,000 the backend refuses with a 409 and the agent's tool returns that message, so the agent can try and fail.
3. **A refer decision has payout 0 and is `decided`.** Referring hands the claim to a handler outside this system.
4. **`POST /api/reset` exists.** The e2e tests need known data, so they call it first. It is a pilot convenience and we would remove it before real use.
5. **The agent does its own arithmetic.** Section 10 of the wording is short, so there is no calculator tool in the pilot. The decision step logs the calculation so a handler can check it.
6. **Scoring against `data/evals/` is not in this plan.** The spec says it is for checking the agent later. I won't open it unless you ask.

## Phase 1: Backend data and read operations

Builds the database, seeding from `data/` with `npm run seed` (`uv run -m backend.seed`), and every read operation in the table plus `reset_data`. Split into `backend/db.py` (SQLite and seeding), `backend/models.py` (Pydantic models) and `backend/main.py` (routes). Adds the database file to `.gitignore`. The database path comes from `UNDERCOVER_DB`, defaulting to `backend/undercover.db`, so tests use a temp file.

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for seeding, each read operation and `reset_data`; no test calls a model
- [x] `npm run seed` deletes the database and rebuilds it, printing `Seeded 25 claims.`, so it works after a decision or with a damaged file
- [x] Starting from an empty database gives 25 claims, 3 handlers, 50 policies, all claims `waiting`
- [x] `GET /api/claims` returns 25 claims in claim id order, each with its status and amount claimed
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents and no decision
- [x] `GET /api/claims/CLM-1001/history` returns previous claims only: the response has no `address`, `phone`, `email` or `date_of_birth`
- [x] `GET /api/policy-wording` starts with `# UnderCover Travel Insurance: Policy Wording`
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] A test fails if any file in `backend/` mentions `evals` or `claims_manual`
- [x] Every route has an `operation_id`, a one-line docstring and no optional inputs (a test checks this against `app.openapi()`)
- [x] `npm run check` passes and the phase is committed

## Phase 2: Backend decisions, sign-off and payment

Builds the write operations and the $1,000 rule. The limit comes from `payout_approval_limit` in `company.json`.

Rules enforced by the backend:

- `start_claim` only from `waiting`, otherwise 409.
- `decide_claim` only from `in_progress`, otherwise 409. Approve needs a payout above 0 and at most the amount claimed; decline and refer need payout 0. An approval over $1,000 puts the claim in `awaiting_sign_off`; everything else becomes `decided`.
- `sign_off_claim` only for a claim in `awaiting_sign_off`, by a known handler. It moves the claim to `decided` and records who signed.
- `pay_claim` only for an approved claim, only for exactly the approved payout, only once. Over $1,000 and not signed off gives 409 with a message saying a handler's sign-off is needed.

Success criteria:

- [x] `uv run pytest backend -q` passes, with a test for each rule above, the happy path and each refusal
- [x] CLM-1001 through the API: start, add two steps, decide approve $420.00, pay $420.00 gives a `decided` claim with the payment recorded
- [x] An approval of $1,250.00 gives status `awaiting_sign_off`, and `pay_claim` with $1,250.00 returns 409 and records no payment
- [x] After `sign_off_claim` with `HND-01`, the same payment returns 200 and the claim is `decided` with the signer shown
- [x] `pay_claim` with a different amount returns 409, and a second payment returns 409
- [x] `decide_claim` on a `waiting` claim, or twice, returns 409
- [x] `list_steps` returns the steps in the order they were added, with timestamps
- [x] Coverage for `backend/` is at least 80% in the `pytest` output
- [x] `npm run check` passes and the phase is committed

## Phase 3: The agent

Builds the agent in `agent/`, replacing the hello-world tool. All access to claims goes through the backend's API; the agent reads no files in `data/`.

- `backend/instructions.md`: the agent's instructions, in plain language. A handler's job described step by step: read the claim, check the policy's dates, plan, add-ons and the customer's claim history, apply the wording section by section, work out the payout using section 10, decide, explain in two or three sentences with the section number, then pay if approved. Refer when it needs someone's judgment or more information. Payouts over $1,000 still get approved, and the payment waits for sign-off.
- Tools: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim`, `pay_claim`. A refused payment comes back to the model as text.
- `run(claim_id, thread_id, llm=None)` keeps its signature. It starts the claim, fetches the instructions, streams the agent while posting each step, and returns the final reply.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order and `uv run -m agent CLM-1001` works one. Each run uses a fresh thread id. The model comes from `MODEL_NAME` or `openai/gpt-6-luna`, as in the skeleton.

Success criteria:

- [x] `uv run pytest agent -q` passes. Tests use a stub model, call the real backend app through `TestClient`, and never call a model
- [x] A stub run on CLM-1001 ends with the claim `decided`, a decision with reason and policy section, a payment and steps recorded
- [x] A stub run that approves $1,250.00 and tries to pay ends `awaiting_sign_off` with no payment, and the model sees the refusal
- [x] A test shows the system prompt sent to the model is exactly what `GET /api/instructions` returns
- [x] A test shows the tools only call `/api/` routes and nothing in `agent/` mentions `evals`, `claims_manual` or opens a file in `data/`
- [x] `uv run -m agent CLM-1001`, with the backend running and the real model, decides the claim, and `GET /api/claims/CLM-1001` shows a decision, a reason of two or three sentences with a policy section, and a list of steps
- [x] `uv run -m agent` with a stub model in a test walks the waiting claims in order, skipping any not `waiting`
- [x] `npm run check` passes and the phase is committed

## Phase 4: Dashboard queue and instructions

Builds the first two screens in `dashboard/`, with the brand applied: Instrument Sans, Instrument Serif for the tagline, JetBrains Mono for ids and amounts, light and dark mode following the system setting, rounded panels with no outline. Navigation is a small hash router (`#/`, `#/claims/CLM-1001`, `#/instructions`), with no new dependency. A typed `api.ts` holds the fetch calls and response types. TypeScript strict, no `any`.

- **Queue** (`#/`): counts for the four statuses, then a table of claims with id, customer, type, summary, amount, status and decision. A status filter on the page. Status colors: Cerulean `waiting`, Coral `in_progress`, Marigold `awaiting_sign_off`, Sea Green `decided`, each with its label and not color alone. Polls every 3 seconds.
- **Instructions** (`#/instructions`): the agent's instructions, read only.

Success criteria:

- [x] `npm run check:ts` passes, with vitest tests for the queue, the filter, the instructions page and the money formatting (`$1,250.00`), and coverage at least 80%
- [x] With `npm run dev` running, `http://localhost:5173/#/` in the Playwright MCP browser shows 25 claims, all `waiting`, and the four counts add up to 25
- [x] After driving CLM-1001 to `decided` through the API, the queue shows it as decided within 3 seconds without a reload
- [x] The filter shows only the claims in the chosen status
- [x] `#/instructions` shows the text from `GET /api/instructions` and has no input or button that edits it
- [x] Screenshots in light and dark mode show the brand fonts and colors, panels with no outlines and no one-sided borders
- [x] The browser console shows no errors
- [x] `npm run check` passes and the phase is committed

## Phase 5: Dashboard claim page

Builds `#/claims/:id`, the claim in full.

- The claim: story, items with amounts, documents with their text, plus the policy (plan, add-ons, dates, travelers) and the customer's earlier claims.
- The decision panel: the decision, payout, reason and policy section, and the payment state (paid, or "Payment waits for a handler's sign-off").
- Steps: the agent's steps in order with times, polling every 2 seconds while the claim is `in_progress`.
- Sign-off: for `awaiting_sign_off`, a handler picker and a "Sign off and pay" button that calls `sign_off_claim` then `pay_claim` for the payout.

Success criteria:

- [x] `npm run check:ts` passes, with tests for each panel, the polling, and the sign-off calling the two operations in order; coverage at least 80%
- [x] In the Playwright MCP browser, `#/claims/CLM-1001` shows the story, 3 items, 4 documents, the policy and the customer's earlier claim before any decision
- [x] After driving the claim through the API (start, steps, decide $420.00, pay), the page shows the decision, reason, policy section, "Paid $420.00" and every step
- [x] While the claim is `in_progress`, a step added through the API appears on the page within 2 seconds without a reload
- [x] For a $1,250.00 approval, the page shows "Payment waits for a handler's sign-off" and the button. Clicking it as Dana Whitfield changes the page to decided and paid, with her name shown
- [x] The page shows a clear message for an unknown claim id
- [x] The browser console shows no errors
- [x] `npm run check` passes and the phase is committed

## Phase 6: End-to-end tests, docs and a real run

- Playwright tests in `e2e/`, each starting with `POST /api/reset`: the queue shows 25 waiting claims; a claim driven through the API shows its decision, steps and payment; the over-limit flow shows the blocked payment and then the sign-off; the instructions page is read-only. The tests never call a model, and the agent's side is played by API calls.
- `docs/STATUS.md` rewritten to say what is built, how to run it (`npm run dev`, `npm run seed`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check`) and the assumptions above as they stand. The skeleton's health test and page stay or are folded in, whichever is simpler.
- A real run of the whole queue with `uv run -m agent`, to see the pilot work end to end. This uses your OpenRouter key and calls the model once or more per claim.

Success criteria:

- [x] `npm run e2e` passes, running twice in a row on the same dev servers
- [x] `docs/STATUS.md` lists every command above and what exists, with no mention of the hello-world skeleton as the current state
- [x] With `npm run dev` running and the key in `.env`, `uv run -m agent` leaves all 25 claims `decided` or `awaiting_sign_off`, and none `waiting` or `in_progress`
- [x] In the Playwright MCP browser, the queue after that run shows each claim's decision, and a claim page shows its reasons and steps
- [x] Any approved claim over $1,000 is `awaiting_sign_off` with no payment, and signing one off through the dashboard pays it
- [x] No file in the repo changed under `data/`, and `data/evals/` was not opened
- [x] `npm run check` passes in full (Python, TypeScript and Playwright) and the result is reported
- [x] The final phase is committed

## Out of scope for the pilot

The claims manual, sign-in, real payments, messages to customers, the held-out and security claims, and scoring the agent against the handlers' decisions.
