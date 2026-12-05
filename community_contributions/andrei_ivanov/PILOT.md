# Andrei Ivanov: the claims pilot

My own build of the Week 1 Day 3 pilot, made with a coding agent: [pilot branch](https://github.com/AndreIvanov79/undercover/tree/pilot).

- A FastAPI and SQLite backend that blocks payment of a payout over $1,000 until a handler signs off
- The UnderCover Agent, which works claims through the backend's API, with an option to use a model on another OpenAI-compatible server
- A React dashboard with the queue, each claim, the agent's steps as it works and sign-off
- Phases 1 to 5 of 6 are done. In phase 6, the free route's limit of 50 model requests a day covered 11 of the 25 claims in a day.

The plan it followed is below.

# Plan: the claims pilot

Builds `docs/SPEC.md` on the stack in `docs/TECH_STACK.md`, in six phases.

## How it fits together

```
agent (command line) --HTTP--> backend (FastAPI + SQLite) <--HTTP-- dashboard (React)
                                   ^
                                   seeded from data/
```

The backend owns the records and the rules. The agent and the dashboard only call its API. A rule that protects money lives in the backend, where no prompt or model mistake can get around it.

### A claim's states

| Status (API) | Label | Reached when |
|---|---|---|
| `waiting` | Waiting | Seeded |
| `in_progress` | In progress | An agent run starts |
| `awaiting_sign_off` | Waiting for sign-off | An approval over $1,000 is recorded |
| `decided` | Decided | A decline or referral is recorded, or an approval is paid |

### Design choices

- **Payment guard.** A payment is accepted only if the claim is approved, the amount equals the approved payout, the claim has not been paid, and a payout over $1,000 has a sign-off. The exact-amount rule stops a large payout from being split into small ones.
- **Sign-off pays.** When a handler signs off, the backend records the sign-off and the payment together, so no claim is left signed off and unpaid. The handler is picked from a list, as there is no sign-in.
- **The agent's reach.** Its tools take no claim id: each run is bound to one claim. It has no sign-off tool.
- **What the agent sees.** The claim, the policy, the customer's earlier claims and the policy wording. Not the claims manual, `data/evals/`, `knowledge.json`, company settings or contact details.
- **Rerunning.** A claim left in progress by a failed run can be run again by id. The new run replaces any unpaid approval and its steps.
- **Steps.** The agent posts each tool call, result and reply to the backend as it happens, and the dashboard polls every second. This is simpler than a streaming connection and is enough for three handlers.
- **No new libraries.** `sqlite3` from the standard library, and hash links in the dashboard instead of a router.

### API

| Method and path | `operation_id` | Used by |
|---|---|---|
| GET `/api/health` | `health` | all |
| GET `/api/claims` | `list_claims` | agent, dashboard |
| GET `/api/claims/{claim_id}` | `get_claim` | agent, dashboard |
| GET `/api/claims/{claim_id}/policy` | `get_claim_policy` | agent, dashboard |
| GET `/api/claims/{claim_id}/history` | `get_claim_history` | agent, dashboard |
| GET `/api/claims/{claim_id}/customer` | `get_claim_customer` | dashboard |
| GET `/api/claims/{claim_id}/outcome` | `get_claim_outcome` | agent, dashboard |
| GET `/api/claims/{claim_id}/steps` | `list_claim_steps` | dashboard |
| POST `/api/claims/{claim_id}/runs` | `start_run` | agent |
| POST `/api/claims/{claim_id}/steps` | `add_claim_step` | agent |
| POST `/api/claims/{claim_id}/decision` | `record_decision` | agent |
| POST `/api/claims/{claim_id}/payment` | `pay_claim` | agent |
| POST `/api/claims/{claim_id}/sign-off` | `sign_off_claim` | dashboard |
| GET `/api/handlers` | `list_handlers` | dashboard |
| GET `/api/policy-wording` | `get_policy_wording` | agent |
| GET `/api/instructions` | `get_instructions` | agent, dashboard |

A decision is `approve`, `decline` or `refer`, with a payout (above zero for an approval, otherwise zero), a reason and a policy section, all required. A request that breaks a rule returns 409 with a plain message. An unknown id returns 404.

## Phase 1: the records

Seed SQLite from `data/` and serve the read operations. First because everything else reads these records.

- `backend/db.py` (schema and seed), `backend/main.py` (routes). The database is seeded on startup when empty. Its path is `backend/undercover.db`, or `UNDERCOVER_DB`.
- `uv run -m backend.reset` puts the data back to the start.
- `backend/instructions.md` holds the agent's instructions.

Success criteria:

- [x] `uv run -m pytest backend` passes, with tests for seeding, each read operation and a 404
- [x] `GET /api/claims` returns 25 claims in queue order, all `waiting`
- [x] `GET /api/claims/CLM-1001` returns the story, items and documents
- [x] `GET /api/claims/CLM-1001/history` returns earlier claims and no contact details
- [x] `GET /api/policy-wording` returns the text of `data/policy_wording.md`
- [x] `uv run -m backend.reset` restores a changed database
- [x] A search of `backend/` finds no reference to `data/evals`

## Phase 2: decisions and payments

The write operations and their rules, tested before any model can call them.

Success criteria:

- [x] Tests cover the whole life of a claim: approve and pay, approve over the limit and sign off, decline, refer, rerun
- [x] Paying a payout of $1,000.00 succeeds without sign-off; $1,000.01 returns 409 and records no payment
- [x] After sign-off the claim is `decided` and has exactly one payment
- [x] Tests show 409 for: paying a different amount, paying twice, paying a declined or undecided claim, deciding a claim that is not in progress, deciding twice, running a decided or signed-off-pending claim, signing off a claim that is not waiting for it
- [x] An approval with a zero payout and a decline with a payout are rejected
- [x] `GET /openapi.json` shows an `operation_id` and a one-line description on every operation, and no optional inputs (a test checks this)

## Phase 3: the agent

Replace the hello-world agent. `create_agent` keeps it small; the harness comes in a later build.

- Instructions come from `GET /api/instructions` and are the system prompt.
- Tools, each one API call: `read_claim`, `read_policy`, `read_claim_history`, `read_policy_wording`, `record_decision`, `pay_claim`. A 409 comes back to the model as the tool's result so it can correct itself.
- `run(claim_id, thread_id)` starts the run, streams the agent and posts each step.
- `uv run -m agent` works every waiting claim in queue order; `uv run -m agent CLM-1001` works one. Each claim gets a new thread id. A run that ends without a decision says so, and the claim stays in progress.

Success criteria:

- [x] `uv run -m pytest agent` passes with a stub model, covering: approve and pay, an over-limit approval whose payment attempt is blocked, decline, a run with no decision, and both command forms
- [x] A test shows the steps stored in order
- [x] A test shows no tool accepts a claim id and no tool can sign off
- [x] With the backend running, `uv run -m agent CLM-1001` (a real model call) ends with a recorded decision, a reason of two or three sentences and a policy section

## Phase 4: the dashboard

The three screens that read data, in the brand's fonts and colors, light and dark.

- **Queue:** a count for each status and a table of claims with status, decision and payout.
- **Claim:** story, items, documents, policy, customer, earlier claims, and the decision with its reason, section and payment.
- **Instructions:** read only.

Success criteria:

- [x] `npm run check:ts` passes, with tests for each screen and coverage of at least 80%
- [x] In the browser (Playwright MCP): the queue lists 25 claims, a claim opens from it, and the instructions page has no editable field
- [x] Screenshots in light and dark mode match `docs/BRAND.md`, and the queue and claim pages fit a 390px wide window without scrolling the page sideways
- [x] The browser console shows no errors

## Phase 5: live steps and sign-off

- The claim page shows the agent's steps and updates its status while a run is going. The queue updates too.
- A claim waiting for sign-off shows the payout, a handler list and a **Sign off and pay** button.
- Playwright tests on their own ports with a freshly reset database. They call the API in the agent's place, so no model is used.

Success criteria:

- [x] `npm run e2e` passes: queue to claim, steps appearing without a reload, and an over-limit claim signed off to `decided`
- [x] The end-to-end tests leave `backend/undercover.db` unchanged
- [x] Vitest covers polling and the sign-off button, including a refused request
- [x] In the browser, during a real `uv run -m agent` run on one claim, steps appear without a reload

## Phase 6: the whole queue

Run the real agent on all 25 claims, fix what breaks and write it up. The default model costs a small amount per run; `MODEL_NAME=openrouter/free` in `.env` is the free route.

Success criteria:

- [ ] After a reset, `uv run -m agent` leaves no claim `waiting` or `in_progress` (with a free model, rate limits may need a second pass)
- [ ] No claim with a payout over $1,000 has a payment without a sign-off, checked through the API
- [x] A handler can sign off one such claim in the browser
- [x] `docs/STATUS.md` lists what is built and every command needed to run it
- [x] `npm run check` passes

## Not in the pilot

- The claims manual, sign-in, real payments and messages to customers.
- Rejecting or changing a decision at sign-off: the spec asks only for sign-off.
- Starting the agent from the dashboard: it runs from the command line.
- Scoring against the handlers' decisions in `data/evals/`. The build does not open that folder.
