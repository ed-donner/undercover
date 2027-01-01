# Plan: the claims pilot

This plan builds the pilot described in `docs/SPEC.md` with the stack in `docs/TECH_STACK.md`. It has six phases. Each phase builds on the last, leaves the checks green, and ends with a commit.

## Approach

The backend is the one source of truth. It starts from `data/` and keeps the claims, their state, the agent's decisions, payments, steps and the agent's instructions in SQLite. The dashboard and the agent both reach it only through its API.

A claim has one status:

| Status | Shown as | Meaning |
|---|---|---|
| `waiting` | Waiting | In the queue; the agent has not started it |
| `in_progress` | In progress | The agent is working on it |
| `awaiting_signoff` | Waiting for sign-off | Approved for over $1,000; payment is blocked until a handler signs off |
| `decided` | Decided | Declined, referred, or approved and paid (including after sign-off) |

A decision is `approve`, `decline` or `refer`. An approval carries a payout. Paying is a separate operation that takes the amount, as the tech stack asks. The $1,000 guardrail lives in the backend, not in the agent: a payment over the limit is refused until a handler signs off, whoever calls the API. A handler's sign-off releases the waiting payment.

The agent is LangChain's `create_agent` on OpenRouter with one entry point, `run(claim_id, thread_id)`. It fetches its instructions from the backend, reads the claim, the policy, the customer's claim history and the policy wording through backend tools, records its decision, and pays approved claims. The tools are built for the one claim, so the model cannot work on a different claim.

The dashboard polls the backend, so statuses, decisions and the agent's steps appear while the agent works. The instructions page shows the same text the agent receives, with no edit control.

The agent works from the policy wording alone. The backend never loads `data/evals/`, `data/security/` or `data/claims_manual.md`, and the pilot has no sign-in, no real payments and no customer messages.

### API at a glance

Every operation has an explicit `operation_id`, a one-line docstring and no optional inputs. Errors are `{"detail": "..."}`.

| Operation | `operation_id` | Purpose |
|---|---|---|
| `GET /api/health` | `health` | Check that the backend is running |
| `GET /api/claims` | `list_claims` | The queue in order, with status, decision and payout |
| `GET /api/claims/{claim_id}` | `get_claim` | One claim in full, with its state, decision, payment and steps |
| `GET /api/policies/{policy_id}` | `get_policy` | A policy with its plan limits and add-ons |
| `GET /api/customers/{customer_id}` | `get_customer` | A customer with their earlier claims |
| `GET /api/policy-wording` | `get_policy_wording` | The policy wording from `data/policy_wording.md` |
| `GET /api/handlers` | `list_handlers` | The handlers, for sign-off |
| `GET /api/instructions` | `get_instructions` | The agent's instructions, read only |
| `POST /api/claims/{claim_id}/start` | `start_claim` | Mark a waiting claim in progress |
| `POST /api/claims/{claim_id}/steps` | `add_claim_step` | Record a step the agent took |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | Record approve, decline or refer with its reasons |
| `POST /api/claims/{claim_id}/pay` | `pay_claim` | Pay the approved payout, blocking over the limit |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | A handler signs off and releases an over-limit payment |

## Phase 1: Backend data and read API

**What it builds**

- `backend/store.py`: a SQLite database, at `UNDERCOVER_DB` or `backend/undercover.db` by default, created and seeded on first use from `data/claims.json`, `data/policies.json`, `data/customers.json`, `data/plans.json`, `data/handlers.json` and `data/company.json`. Claims keep their file order as queue position and start with status `waiting` (the file's `open` means waiting). The schema holds the workflow fields (decision, payout, explanation, policy section, payment and sign-off) and a `steps` table.
- `backend/main.py`: the read operations above. `GET /api/claims` returns `{"claims": [...]}` with `claim_id`, `summary`, `claim_type`, `customer_name`, `amount_claimed`, `submitted_on`, `status`, `decision` and `payout`. `GET /api/claims/{claim_id}` returns the claim fields, the workflow fields and `steps` as `{"sequence", "description", "at"}`. `GET /api/policies/{policy_id}` adds `plan_details` and resolves `add_ons` codes to the add-on records from `data/plans.json`. `GET /api/policy-wording` returns `{"wording": ...}` with the full wording in `data/policy_wording.md`. `GET /api/handlers` returns `{"handlers": [...]}`.
- Tests in `backend/tests/` against a temporary database.

**Why**

Both the agent and the dashboard depend on this data, and it is worth checking the data is right and the answer key is out of reach before adding any workflow.

**Success criteria**

- [x] `npm run check:python` passes: ruff, pyright and pytest, with coverage at or above 80%.
- [x] `GET /api/claims` returns 25 claims in the order of `data/claims.json`, CLM-1001 first and CLM-1025 last. Every claim has `status: "waiting"`, `decision: null`, `payout: null` and a customer name. CLM-1001 has customer Maya Patel, summary "Flight home canceled by the airline, rebooked the next morning", type `trip_delay` and `amount_claimed: 420.0`.
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items starting with "Airport hotel, one night" at 245.0, 4 documents starting with "Meridian Air cancellation notice", `amount_claimed: 420.0`, `status: "waiting"` and an empty `steps` list.
- [x] `GET /api/claims/CLM-9999` returns 404 with `{"detail": "Claim CLM-9999 was not found."}`. Unknown policies and customers return the same style of 404 message.
- [x] `GET /api/policies/POL-2001` returns plan `premium`, `plan_details` named "UnderCover Premium" with its limits (for example `trip_delay_waiting_hours: 6`, `deductible: 50.0`), the Rome trip from 2026-06-10 to 2026-06-18, `travelers: ["Maya Patel"]` and `add_ons: []`. `GET /api/policies/POL-2009` returns an Electronics Plus add-on with `electronics_per_item_limit: 1200.0`.
- [x] `GET /api/customers/CUS-3001` returns Maya Patel with one previous claim: CLM-0412, approved, $140.0.
- [x] `GET /api/policy-wording` returns `wording` identical to `data/policy_wording.md`, starting "# UnderCover Travel Insurance: Policy Wording".
- [x] `GET /api/handlers` returns the 3 handlers from `data/handlers.json`, with `handler_id`, `name` and `can_approve_over_limit`.
- [x] The seeded claim ids are exactly the 25 ids in `data/claims.json`; CLM-1901 is absent, and no module in `backend/` references `evals`, `security` or `claims_manual`.
- [x] A test of the OpenAPI schema asserts every `/api` operation has an explicit non-empty `operationId`, a one-line docstring, and no optional query, path or body input. The test covers operations added in later phases too.
- [x] Deleting `backend/undercover.db` and starting the backend recreates and reseeds it. Tests use a temporary database file and leave the dev database untouched.

## Phase 2: Backend workflow, decisions, payments and sign-off

**What it builds**

- `POST /api/claims/{claim_id}/start`, no body: `waiting` to `in_progress`, with the step "Started working on the claim". Any other status is 409.
- `POST /api/claims/{claim_id}/steps`, body `{"description": str}`: appends the next numbered step with a UTC timestamp.
- `POST /api/claims/{claim_id}/decision`, body `{"decision": "approve" | "decline" | "refer", "payout": number, "explanation": str, "policy_section": str}`. Only an `in_progress` claim can be decided, and only once. Approve needs a payout above $0; decline and refer need a payout of $0. An approval at or under the company's `payout_approval_limit` sets `decided`; an approval over it sets `awaiting_signoff`. The step is "Recorded decision: approve $850.00", "Recorded decision: decline" or "Recorded decision: refer".
- `POST /api/claims/{claim_id}/pay`, body `{"amount": number}`: the separate payment operation. It requires an approval and the amount must equal the approved payout. On a claim waiting for sign-off with a payout over the limit it returns 409 with the message "Payment blocked: payout of $1,250.00 is over the $1,000.00 approval limit and needs a handler's sign-off", records that step, and changes no payment. Otherwise it records `paid_amount` and `paid_at`, sets the step "Paid $850.00" and the status `decided`.
- `POST /api/claims/{claim_id}/sign-off`, body `{"handler_id": str}`: only on a claim waiting for sign-off, with a known handler who can approve over the limit. It records `signed_off_by` and `signed_off_at`, pays the approved payout, sets the claim `decided`, and records the steps "Signed off by Dana Whitfield" then "Paid $1,250.00".
- Every mutation returns the updated claim detail. Money in messages uses the US format `$1,250.00`.

**Why**

The workflow rules, and above all the $1,000 guardrail, must hold in the backend so that no caller, the agent included, can pay a claim without the sign-off it needs. Handlers sign off and the waiting payment is released in one operation.

**Success criteria**

- [x] `npm run check:python` passes, with tests for every rule and error below.
- [x] `POST /api/claims/CLM-1001/start` returns 200 with `status: "in_progress"` and the sole step "Started working on the claim". Starting it again, or starting a decided or waiting-for-sign-off claim, returns 409 and changes nothing.
- [x] `POST /api/claims/CLM-1001/steps` with `{"description": "Read the claim"}` returns 200 with a second step of sequence 2 and a timestamp. An empty description is rejected with 422; an unknown claim is 404.
- [x] On a started claim, a decision of approve with payout 850.0 and an explanation and `policy_section: "Section 3: Trip Delay"` returns 200 with `status: "decided"`, the decision, payout, explanation and section stored, `paid_amount: null` and the step "Recorded decision: approve $850.00".
- [x] An approval of 1250.0 sets `status: "awaiting_signoff"`, payout 1250.0, `paid_amount: null` and the step "Recorded decision: approve $1,250.00".
- [x] Decline and refer with payout 0 set `decided` and the steps "Recorded decision: decline" and "Recorded decision: refer". Approve with payout 0 is 400; decline or refer with a payout above 0 is 400; a decision before start or a second decision is 409; an unknown decision, an empty explanation or an empty section is 422.
- [x] `POST /api/claims/CLM-1001/pay` with `{"amount": 850.0}` on an approved $850.00 claim returns 200 with `paid_amount: 850.0`, a `paid_at` timestamp and the step "Paid $850.00". A wrong amount is 400; paying a claim with no approval, a declined or referred claim, or an already paid claim is 409; in each error no payment is recorded.
- [x] On a claim approved for $1,250.00 and waiting for sign-off, a direct `POST /api/claims/{id}/pay` with `{"amount": 1250.0}` returns 409 with exactly the message "Payment blocked: payout of $1,250.00 is over the $1,000.00 approval limit and needs a handler's sign-off", adds that text as a step, and leaves `status: "awaiting_signoff"` and `paid_amount: null`. This holds without going through the agent.
- [x] Boundary: a payout of exactly $1,000.00 is paid without sign-off; a payout of $1,000.01 waits for sign-off and its payment is blocked.
- [x] `POST /api/claims/{id}/sign-off` with `{"handler_id": "HND-01"}` on a claim waiting for sign-off returns 200 with `status: "decided"`, `signed_off_by: "HND-01"`, `signed_off_at`, `paid_amount` equal to the payout, `paid_at`, and the steps "Signed off by Dana Whitfield" then "Paid $1,250.00". An unknown handler is 404; a claim not waiting for sign-off is 409; a handler whose `can_approve_over_limit` is false is refused; paying after sign-off is 409 because it is paid.
- [x] The OpenAPI contract test still passes and all tests use a temporary database.

## Phase 3: Agent tools, instructions and command line

**What it builds**

- `backend/instructions.md`, served at `GET /api/instructions` as `{"instructions": ...}` and never writable. It tells the agent to:
  - work one claim: read the claim, the policy, the customer's claim history, then the policy wording;
  - decide approve, decline or refer from the policy wording alone: approve when the wording covers the claim and the documents support it, decline when the wording excludes it or does not cover it, refer when it needs someone's judgment or more information, such as a missing required document;
  - work out an approved payout with section 10 of the wording, in US dollars;
  - call `record_decision` with a two or three sentence explanation, the policy section (for example "Section 5: Baggage and Personal Effects") and a payout, using 0 for decline and refer;
  - pay an approved claim with `pay_claim` for the payout. If payment is blocked because the payout is over $1,000.00, leave it waiting for sign-off and say so; do not retry;
  - end with a short reply giving the decision, payout and section.
- `agent/main.py`: `make_tools(claim_id)` builds the tools for one claim, each calling the backend API:
  - `read_claim()` calls `GET /api/claims/{claim_id}` and records "Read the claim".
  - `read_policy(policy_id)` calls `GET /api/policies/{policy_id}` and records "Read policy POL-2001 (UnderCover Premium)".
  - `read_customer_history(customer_id)` calls `GET /api/customers/{customer_id}` and records "Read the customer's claim history".
  - `read_policy_wording()` calls `GET /api/policy-wording` and records "Read the policy wording".
  - `record_decision(decision, payout, explanation, policy_section)` calls `POST /api/claims/{claim_id}/decision`.
  - `pay_claim(amount)` calls `POST /api/claims/{claim_id}/pay`; on success returns "Paid $850.00.", and on a refusal returns the backend's message to the model without raising.
- `run(claim_id, thread_id, llm=None)` keeps its signature: it fetches the instructions from `GET /api/instructions` for the system prompt, starts the claim with `POST /api/claims/{claim_id}/start`, builds the tools for the claim, runs `create_agent` with the model from `MODEL_NAME` or default `openai/gpt-6-luna` at low reasoning effort, and returns the final reply. Starting a claim that is not waiting raises a clear error carrying the backend's message.
- `agent/__main__.py`: `uv run -m agent` gets the queue, works every waiting claim in queue order, and prints one line per claim, `CLM-1001: <final reply>`; when none are waiting it prints `No waiting claims.` `uv run -m agent CLM-1001` works that one claim with thread id CLM-1001. Asking for a claim that is not waiting prints the backend's reason and exits with code 1 without changing the claim.
- Tests in `agent/tests/` with a stub model and a temporary backend database.

**Why**

Keeping every read and write behind the backend API, with tools fixed to one claim, keeps the agent inside the same rules as the screens. Serving the instructions from the backend gives the dashboard the exact text the agent obeys, with one place to maintain it.

**Success criteria**

- [x] `GET /api/instructions` returns `instructions` identical to `backend/instructions.md`. No route writes instructions. The text covers each point above, names the tools and the $1,000.00 rule, says to decide from the policy wording alone, and does not mention the claims manual or any answer key.
- [x] `npm run check:python` passes. Every agent test uses a stub model and a temporary database; no test calls a real model.
- [x] Each read tool fetches from the backend API and records its step: `read_claim` gives "Read the claim"; `read_policy("POL-2001")` gives "Read policy POL-2001 (UnderCover Premium)" plus the plan limits and add-ons; `read_customer_history("CUS-3001")` gives "Read the customer's claim history"; `read_policy_wording()` gives "Read the policy wording" and the wording text. No tool takes a claim id argument.
- [x] `record_decision` records through the decision operation. `pay_claim(850)` pays and returns "Paid $850.00."; `pay_claim(1250)` on an over-limit approval returns the blocked message without raising, and the claim stays `awaiting_signoff` with the blocked step and no payment.
- [x] With a stub model scripting read_claim, read_policy("POL-2001"), read_customer_history("CUS-3001"), read_policy_wording, record_decision(approve, 850.0, explanation, section) and pay_claim(850.0), `run("CLM-1001", "thread-1", stub)` returns the final reply and leaves CLM-1001 `decided`, approved for 850.0, paid 850.0, with steps in order: "Started working on the claim", "Read the claim", "Read policy POL-2001 (UnderCover Premium)", "Read the customer's claim history", "Read the policy wording", "Recorded decision: approve $850.00", "Paid $850.00".
- [x] With a stub script recording an approval of 1250.0 and calling pay_claim(1250.0), the claim ends `awaiting_signoff` with `paid_amount: null` and steps ending "Recorded decision: approve $1,250.00" then the blocked-payment step.
- [x] With stub scripts for decline and refer, the decision, explanation and section are stored, payout is 0, the status is `decided` and nothing is paid.
- [x] A test confirms the system prompt given to the agent comes from `GET /api/instructions` and that `agent/` holds no copy of the instructions. The model tests still pass: `MODEL_NAME` when set, otherwise `openai/gpt-6-luna` with low reasoning effort.
- [x] Command line tests: `CLM-1001` works that claim with thread id CLM-1001 and prints `CLM-1001: <final reply>`; with no argument it works every waiting claim in queue order and skips the rest; with none waiting it prints `No waiting claims.` and exits 0; a claim that is not waiting prints the backend's reason (for example "Claim CLM-1001 is decided and cannot be started.") and exits 1 without changing it.

## Phase 4: Dashboard shell, queue and instructions

**What it builds**

- Replace the skeleton page with a React app in `dashboard/src/`: typed API helpers with interfaces and no `any`, an `App` with the UnderCover header and navigation "Claims" and "Agent instructions", a queue page, and an instructions page.
- Queue page: polls `GET /api/claims` every 2 seconds. Claims stay in queue order and show claim id, customer, summary, claimed amount, status badge and, once decided, the decision and payout. Status badges use the brand palette and the labels Waiting, In progress, Waiting for sign-off and Decided.
- Instructions page: shows `GET /api/instructions` as read-only text, with no input, textarea or save control.
- Styling in one stylesheet using the brand: Instrument Sans for headings and body, Instrument Serif for a short tagline, JetBrains Mono for claim ids, amounts and steps; the brand colors and the light and dark surfaces, following the system color scheme. Rounded panels without outlines, no one-edge borders and no gradients. Money formatted as `$1,250.00`; plain, short labels.
- Loading and error messages in plain business English, and unit tests updated to cover the new pages. The skeleton dashboard test and e2e health test are replaced.

**Why**

The team sees the queue first, and the instructions page completes the read-only requirements of the spec. Building the shell here gives the claim detail page a styled home in the next phase.

**Success criteria**

- [x] `npm run check` passes: Python checks, TypeScript format, lint, types, vitest with at least 80% statement coverage, and Playwright e2e.
- [x] With `npm run dev` and a fresh database, the browser (checked with the Playwright MCP server) at http://localhost:5173 shows "UnderCover", the navigation "Claims" and "Agent instructions", and the queue. All 25 claims are listed in queue order; the first row is CLM-1001, Maya Patel, "Flight home canceled by the airline, rebooked the next morning", $420.00, "Waiting". No exclamation marks; money always formatted like $1,250.00.
- [x] The status badges show the labels Waiting, In progress, Waiting for sign-off and Decided with the brand palette and the ink contrast BRAND.md asks for.
- [x] Live update: after `POST /api/claims/CLM-1001/start` from the terminal, the queue shows CLM-1001 as "In progress" within 2 seconds without reloading; a decision and payment recorded through the API update the row to "Waiting for sign-off" or "Decided" with its decision and payout within 2 seconds.
- [x] "Agent instructions" shows the full text from `GET /api/instructions` as read-only content, with no editable field or save button on the page.
- [x] The look follows BRAND.md in both light and dark system color schemes (checked in the browser): fonts as named, rounded panels without outlines, no border on one edge of a panel, no thin line across the top of the page, no heavy gradients, light on `#F0F4F5` with white panels or dark on `#04232E` with black panels.
- [x] Unit tests cover the queue rendering and order, status labels, polling refresh, instructions read-only view, navigation, and loading and error states.
- [x] Playwright e2e tests cover the queue with all 25 claims and the instructions page, against a fresh test database.

## Phase 5: Claim detail, live steps and sign-off

**What it builds**

- Claim detail page opened by clicking a claim in the queue, with a link back to claims. It loads the claim detail, its policy and its customer, and polls the claim detail every second so the status and steps stay live.
- The page shows the claim in full: story, type, incident date and location, submitted date, amount claimed, items with descriptions, categories and amounts, and documents with names, types and content. It also shows the policy with plan name and limits, add-ons, purchase date, channel, trip and travelers; the customer with contact details, customer since and previous claims; the decision with decision, payout, explanation and relevant policy section; the payment and sign-off details; and the agent's steps in order with times.
- When a claim is waiting for sign-off, the page offers a handler choice from `GET /api/handlers` and a "Sign off payout" button that posts the chosen `handler_id` to `POST /api/claims/{claim_id}/sign-off` and refreshes the claim. Other states show no sign-off control.
- Playwright test setup for a deterministic run: its own backend on port 8001 with a fresh `backend/e2e.db` database deleted in global setup, and its own dashboard on port 5174 proxying to 8001. E2e never touches the dev database and runs whether or not `npm run dev` is running.
- A pilot e2e spec covering the queue, instructions, claim detail, an under-limit approval and payment recorded through the API, the blocked over-limit payment and the sign-off in the browser, and decline and refer views. Unit tests for the claim page.

**Why**

This phase completes what the team needs to see: each claim in full with the agent's decision and reasons, and what the agent is doing step by step while it works. Sign-off is the human side of the $1,000 rule. The separate e2e ports and database keep the check repeatable.

**Success criteria**

- [x] `npm run check` passes end to end, including the new Playwright tests.
- [x] Clicking CLM-1001 in the browser shows: status Waiting; summary and the full story; incident date 2026-06-18 and location Rome, Italy; submitted 2026-06-24; amount claimed $420.00; all 3 items and their amounts; all 4 documents with their content, starting with "Meridian Air cancellation notice"; policy UnderCover Premium, its limits, no add-ons, purchased 2026-04-22 through Meridian Air checkout, trip Rome, Italy from 2026-06-10 to 2026-06-18 costing $3,100.00, traveler Maya Patel; customer Maya Patel with email, phone, address, customer since 2023-04-11 and the earlier claim CLM-0412 "Checked bag arrived 30 hours late in Lisbon", approved, $140.00; a note that no decision is recorded yet; no steps; no sign-off control.
- [x] Live steps: while CLM-1001 is open, starting it and posting "Read the claim" through the API makes the status "In progress" and the step appear within 2 seconds without reloading. Recording an approval of $850.00 and paying it through the API updates the page within 2 seconds to Decided, decision Approve, payout $850.00, the full explanation, the relevant policy section, "Paid $850.00" and the steps in order including "Paid $850.00".
- [x] Over-limit and sign-off: with CLM-1002 started, approved for $1,150.00 and its payment attempted and refused through the API, the page shows "Waiting for sign-off", decision Approve, $1,150.00, explanation, policy section, the blocked-payment step and no payment. The sign-off control lists Dana Whitfield, Marcus Oyelaran and Priya Raman. Choosing Dana Whitfield and clicking "Sign off payout" updates the claim to Decided, shows "Signed off by Dana Whitfield" and "Paid $1,150.00", adds the steps "Signed off by Dana Whitfield" then "Paid $1,150.00", and shows Decided in the queue.
- [x] Decline and refer: a claim declined through the API and another referred show the decision, explanation and relevant policy section, with no payout amount and no sign-off control.
- [x] The claim page keeps the Phase 4 brand rules in light and dark schemes, uses plain business English and US spelling, and formats every amount in dollars like $1,250.00.
- [x] Unit tests cover the claim page in waiting, in progress, waiting-for-sign-off and decided states, the sign-off form posting the chosen handler and refreshing, polling updates, and loading and error states, with at least 80% statement coverage.
- [x] `npm run e2e` uses the dedicated ports and fresh database, passes with and without `npm run dev` running, and never writes to the dev database.

## Phase 6: Run the pilot for real, document it and check everything

**What it builds**

- `docs/STATUS.md` rewritten to describe what is built and how to run it: `npm run dev`, `uv run -m agent` (every waiting claim in queue order), `uv run -m agent CLM-1001` (one claim), `npm run check`, the `MODEL_NAME` setting for a free model, and how to reset (`backend/undercover.db` deleted and recreated on the next start). No emojis.

**Why**

The pilot is only done when the real agent has worked real claims through the dashboard, with the guardrail visible, and the commands the team needs are written down.

**Success criteria**

- [x] With a fresh database and the model from `.env` (or `MODEL_NAME=openrouter/free`), `npm run dev` runs and `uv run -m agent CLM-1001` finishes without error and prints a reply beginning `CLM-1001:`. In the browser, CLM-1001 shows a recorded decision with its explanation and relevant policy section, the agent's steps in order, and either its payment or "Waiting for sign-off" when the payout is over $1,000.00.
- [ ] `uv run -m agent` works every remaining waiting claim in queue order. Afterwards the queue shows no Waiting claims, and all 25 claims have a decision from the agent with an explanation and policy section. If any claim is waiting for sign-off, signing one off as a handler in the browser turns it Decided and paid.
  - Blocked by the OpenRouter account, not the code. The paid default model returned 402 (`in_flight_budget_exhausted`; the account has 0 credits), and the free models reached their daily limit of 50 requests on 2026-12-28 after the real run of CLM-1001. The single-claim real run and dashboard check passed with a free model, and the full queue flow, including sign-off, is covered by the stub-model tests and the Playwright tests. Run `uv run -m agent` with credits or after the daily reset to finish the queue.
- [x] Deleting `backend/undercover.db` and restarting the backend returns the queue to 25 Waiting claims.
- [x] `docs/STATUS.md` lists what is built and every command above, and no longer describes a hello-world skeleton.
- [x] No file in `backend/`, `agent/` or `dashboard/` reads `data/evals/`, `data/security/` or `data/claims_manual.md`; the agent reaches its data and instructions only through the backend API.
- [ ] `npm run check` passes, every checkbox in this plan is ticked, and the results are reported.
  - `npm run check` passes. All boxes are ticked except the full-queue real-model run above.

## Out of scope for the pilot

No claims manual rules, no sign-in, no real payments, no messages to customers, and no scoring against `data/evals/`. The agent never sees the handler decisions.
