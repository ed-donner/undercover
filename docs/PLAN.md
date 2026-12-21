# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds UnderCover's records and enforces its rules, the UnderCover Agent that works the queue through the backend's API, and a dashboard where handlers watch the queue, read each claim and the agent's work, sign off large payouts and read the agent's instructions.

It grows the hello-world skeleton in six phases. Each phase is built with its tests, checked against its criteria, and committed before the next one starts.

## How it fits together

```
dashboard (React, :5173) ──/api──► backend (FastAPI, :8000) ──► SQLite (undercover.db)
                                        ▲                        seeded from data/
agent (uv run -m agent) ──── httpx ─────┘                        (never data/evals/)
  └── model on OpenRouter: openai/gpt-6-luna at low effort, or MODEL_NAME
```

## Key decisions

1. **The backend owns every rule.** The agent can only do what the API lets it do. The $1,000 sign-off rule lives in the payment operation itself, so the payment is blocked whatever the agent tries. The agent has no sign-off tool at all.
2. **One status per claim, with four values:** `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`, matching the spec's four states. A referral is a decision, so a referred claim is `decided` with the decision `refer`.
3. **Recording the decision sets the status.** An approval over the limit goes to `waiting_for_sign_off`; every other decision goes to `decided`. The agent learns which from the response, so its instructions never need the $1,000 figure. The limit is read from `data/company.json`, never written into the code.
4. **A handler's sign-off releases the payment.** Signing off is one action in the dashboard: it records the handler and pays the approved payout through the same code the payment operation uses. Paying stays a separate operation that takes the amount, as `docs/TECH_STACK.md` asks.
5. **SQLite through Python's built-in `sqlite3`, no ORM.** There are five tables and a few simple queries. Each seeded record is kept as JSON beside the columns we query and update.
6. **The agent's instructions live in the backend** as `backend/instructions.md`, served by `GET /api/instructions`. The agent loads them at the start of each run, and the dashboard shows the same text, read only. This meets "it reaches claims and its instructions only through the backend's API".
7. **Steps are recorded as the agent works.** `run()` streams the agent's updates and posts each model message, tool call and tool result to the backend. The dashboard refreshes every 2 seconds. Polling is the simplest way to show live work for three handlers, with no websockets to build or test.
8. **Queue order is the order of `data/claims.json`**, which is CLM-1001 to CLM-1025. That isn't submission-date order. If you'd rather work oldest-submitted first, it's a one-line change.
9. **Hash routes in the dashboard** (`#/`, `#/claims/CLM-1001`, `#/instructions`), with no router dependency for three pages.
10. **The end-to-end tests get their own servers.** Playwright runs a backend on port 8001 with a freshly seeded database in the system temp folder, and a dashboard on port 5174 whose `/api` proxy reads `BACKEND_URL`. Each run starts from a clean queue, and `npm run check` never touches your dev data while `npm run dev` is running.
11. **The agent sees only what it needs.** The backend never loads `data/evals/`, `data/security/`, the claims manual, `knowledge.json` or `plans.json`, because the spec doesn't ask for them in the pilot. The agent reads a customer's name and earlier claims, never their contact details.
12. **No new dependencies.** Everything we need is already in `pyproject.toml` and `package.json`.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. A test checks all three for every operation.

| Method | Path                                 | `operation_id`       | What it does                                                                          |
| ------ | ------------------------------------ | -------------------- | ------------------------------------------------------------------------------------- |
| GET    | `/api/health`                        | `health`             | Already there                                                                         |
| GET    | `/api/claims`                        | `list_claims`        | The queue in order, with each claim's customer, type, amount, status, decision and payout |
| GET    | `/api/claims/{claim_id}`             | `get_claim`          | One claim in full, with its decision, sign-off and payment                            |
| GET    | `/api/policies/{policy_id}`          | `get_policy`         | One policy                                                                            |
| GET    | `/api/customers/{customer_id}/history` | `get_claim_history` | A customer's name and earlier claims                                                  |
| GET    | `/api/policy-wording`                | `get_policy_wording` | The policy wording and its version                                                    |
| GET    | `/api/handlers`                      | `list_handlers`      | The claims handlers                                                                   |
| GET    | `/api/instructions`                  | `get_instructions`   | The agent's instructions                                                              |
| POST   | `/api/claims/{claim_id}/start`       | `start_claim`        | Move a waiting claim to in progress                                                   |
| GET    | `/api/claims/{claim_id}/steps`       | `list_steps`         | The agent's steps on a claim, in order                                                |
| POST   | `/api/claims/{claim_id}/steps`       | `add_step`           | Record one step: its kind (`message`, `tool_call` or `tool_result`) and its text      |
| POST   | `/api/claims/{claim_id}/decision`    | `decide_claim`       | Record approve, decline or refer, with the payout, the reason and the policy section  |
| POST   | `/api/claims/{claim_id}/payment`     | `pay_claim`          | Pay an approved claim the given amount                                                |
| POST   | `/api/claims/{claim_id}/sign-off`    | `sign_off_claim`     | A handler signs off an approval over the limit, which pays it                         |

Errors: 404 for an unknown id, 409 when the claim is in the wrong state, 403 when a payment needs a sign-off or a handler may not give one, and 422 for invalid input.

## A claim's life

```
waiting ──start──► in_progress ──decide: decline, refer, or approve up to $1,000──► decided ──agent pays──► paid
                        │
                        └──decide: approve over $1,000──► waiting_for_sign_off ──handler signs off──► decided and paid
```

`pay_claim` pays only when all of these hold: the decision is approve, the amount equals the approved payout, the claim isn't paid yet, and, if the amount is over the limit, a handler has signed off. Exactly $1,000.00 is within the limit.

## The agent

Its tools are the only way it touches anything, and each one calls the API:

| Tool                                                           | Calls                            |
| -------------------------------------------------------------- | -------------------------------- |
| `get_claim(claim_id)`                                          | `GET /api/claims/{id}`           |
| `get_policy(policy_id)`                                        | `GET /api/policies/{id}`         |
| `get_claim_history(customer_id)`                               | `GET /api/customers/{id}/history` |
| `get_policy_wording()`                                         | `GET /api/policy-wording`        |
| `decide_claim(claim_id, decision, payout, reason, policy_section)` | `POST .../decision`          |
| `pay_claim(claim_id, amount)`                                  | `POST .../payment`               |

A tool returns the API's response text either way, so when a payment is blocked the agent reads the refusal and carries on.

`run(claim_id, thread_id)` loads the instructions, starts the claim, runs `create_agent` with the six tools, posts each step as it streams, and returns the final reply. The instructions tell the agent to read the claim, the policy, the claim history and the wording; decide from the wording alone; work out the payout as section 10 of the wording describes; refer when a document is missing or the claim needs a person's judgment; record the decision with two or three sentences and the section it rests on; then pay only if the claim comes back `decided` and approved.

The command line:

- `uv run -m agent` works every waiting claim in queue order.
- `uv run -m agent CLM-1001` works one claim.

Each prints one line per claim, taken from the backend after the run, such as `CLM-1001  approve  $420.00  decided`.

---

## Phase 1: The backend's records and the queue

**Builds**

- `backend/db.py`: the database path (`UNDERCOVER_DB`, default `undercover.db` at the repo root, which git ignores), a connection helper and the schema. Tables: `claims` (the claim as JSON, plus queue position, status, decision, payout, reason, policy section, sign-off and payment columns), `policies`, `customers`, `handlers` and `steps`.
- `backend/seed.py`: `uv run -m backend.seed` rebuilds the database from `data/claims.json`, `policies.json`, `customers.json` and `handlers.json`, with every claim `waiting`. The backend also seeds at startup if the database file is missing, so a first `npm run dev` just works.
- `backend/main.py` and `backend/models.py`: the read operations `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording` and `list_handlers`, with Pydantic response models.
- `conftest.py` at the repo root: a fixture that gives each test a freshly seeded database in a temp folder and a test client. It's shared by the backend's and the agent's tests, and ruff and pyright include it.
- A contract test that walks the OpenAPI schema.

**Why first:** everything else reads from this. Getting the records and statuses right before any writes keeps the later phases small.

**Success criteria**

- [x] `uv run -m backend.seed` prints `Seeded 25 claims, 50 policies, 49 customers and 3 handlers into undercover.db`.
- [x] With the backend running, `curl -s localhost:8000/api/claims | jq 'length, ([.[].status] | unique), .[0].claim_id, .[-1].claim_id'` prints `25`, `["waiting"]`, `"CLM-1001"` and `"CLM-1025"`.
- [x] `curl -s localhost:8000/api/claims/CLM-1001 | jq '.status, (.items | length), (.documents | length), .decision'` prints `"waiting"`, `3`, `4` and `null`.
- [x] `curl -s -o /dev/null -w '%{http_code}' localhost:8000/api/claims/CLM-9999` prints `404`, and the same holds for an unknown policy and customer.
- [x] `curl -s localhost:8000/api/policies/POL-2001 | jq '.plan, .travelers'` prints `"premium"` and `["Maya Patel"]`.
- [x] `curl -s localhost:8000/api/customers/CUS-3001/history | jq 'keys, .name, [.previous_claims[].claim_id]'` shows only `customer_id`, `name` and `previous_claims`, then `"Maya Patel"` and `["CLM-0412"]`.
- [x] `curl -s localhost:8000/api/policy-wording | jq -r '.version, (.text | split("\n")[0])'` prints `2026.1` and `# UnderCover Travel Insurance: Policy Wording`.
- [x] `curl -s localhost:8000/api/handlers | jq length` prints `3`.
- [x] After deleting `undercover.db`, starting the backend recreates it and `/api/claims` lists 25 claims.
- [x] The contract test passes: every operation has an `operation_id`, a one-line description and only required inputs.
- [x] A test confirms the seeded database holds exactly the 25 queue claims, and `grep -rn "evals" backend agent` prints nothing.
- [x] `npm run check:python` passes with coverage of at least 80%.

## Phase 2: Decisions, payments and the sign-off rule

**Builds**

- The write operations `start_claim`, `add_step`, `list_steps`, `decide_claim`, `pay_claim` and `sign_off_claim`, and `get_instructions`.
- The decision's rules: `decision` is one of approve, decline or refer; an approval pays more than $0; a decline or a referral pays $0; `reason` and `policy_section` are required. The approval limit comes from `data/company.json`.
- One internal `pay()` used by both `pay_claim` and `sign_off_claim`, so there's a single place where money moves.
- `backend/instructions.md`: the agent's instructions, as described under "The agent" above.

**Why now:** the rules from the spec belong in the backend, and testing them here through the API, with no model involved, shows they hold whatever an agent does.

**Success criteria**

- [x] Tests pass for each path:
  - [x] start: a waiting claim moves to `in_progress`; starting it again returns 409.
  - [x] steps: added steps come back in order with their kind, text and time.
  - [x] decide: a claim that isn't in progress returns 409; an approval with a $0 payout, a decline or referral with a payout, or an unknown decision returns 422; deciding twice returns 409.
  - [x] decide: approve $420.00 and approve $1,000.00 go to `decided`; approve $1,000.01 goes to `waiting_for_sign_off`; decline and refer go to `decided` with a $0 payout.
  - [x] pay: an approval within the limit is paid and the amount and time are recorded; a different amount from the approved payout, a declined, referred or undecided claim, and a second payment each return 409.
  - [x] pay: an approval over the limit without a sign-off returns 403, records no payment and leaves the status at `waiting_for_sign_off`.
  - [x] sign-off: an unknown handler returns 404; a claim not waiting for sign-off returns 409; a handler without `can_approve_over_limit` returns 403; a valid sign-off moves the claim to `decided`, records the handler and the time, and pays the approved payout.
  - [x] instructions: `GET /api/instructions` returns the text of `backend/instructions.md`.
- [x] A walkthrough with curl on a freshly seeded backend, using test values that aren't a judgment on the claim:
  - [x] `curl -s -X POST localhost:8000/api/claims/CLM-1002/start | jq .status` prints `"in_progress"`.
  - [x] Posting `{"decision": "approve", "payout": 1150, "reason": "...", "policy_section": "..."}` to `/api/claims/CLM-1002/decision` returns status `"waiting_for_sign_off"`.
  - [x] Posting `{"amount": 1150}` to `/api/claims/CLM-1002/payment` returns 403 with `A payout over $1,000.00 needs a handler's sign-off.`
  - [x] Posting `{"handler_id": "HND-01"}` to `/api/claims/CLM-1002/sign-off`, then `jq '.status, .payment.amount, .sign_off.handler_name'`, prints `"decided"`, `1150.0` and `"Dana Whitfield"`.
  - [x] `uv run -m backend.seed` puts CLM-1002 back to `waiting`.
- [x] `grep -rn "1000\|1,000" backend --include='*.py' --exclude-dir=tests` prints nothing: the limit comes only from `data/company.json`.
- [x] `npm run check:python` passes with coverage of at least 80%.

## Phase 3: The UnderCover Agent

**Builds**

- `agent/tools.py`: the six tools above, each a thin call to the API through the existing `backend()` client.
- `agent/main.py`: `run(claim_id, thread_id)`, which loads the instructions from the API, starts the claim, streams `create_agent` with `stream_mode="updates"`, and posts each model message, tool call and tool result as a step. The `model()` function stays as it is. The skeleton's `check_backend` tool goes.
- `agent/__main__.py`: `uv run -m agent` and `uv run -m agent CLM-1001`, with a new thread id for each claim and one line printed per claim.
- Tests with the skeleton's stub model, against the test backend from Phase 1.

**Why now:** the backend is complete, so the agent can be tested end to end against it. The stub model scripts the tool calls a real model would make, which tests the wiring and the rules without spending anything.

**Success criteria**

- [x] Tests pass, with no model calls:
  - [x] A scripted run on CLM-1001 that reads the claim, the policy, the history and the wording, approves $420.00 and pays it ends `decided` and paid $420.00, and its steps hold every tool call, every result and the final message, in order.
  - [x] A scripted run that approves a claim for $1,150.00 and then calls `pay_claim` gets the 403 refusal back as the tool's result; no payment is recorded and the claim stays `waiting_for_sign_off`.
  - [x] The system prompt the model receives is the text from `GET /api/instructions`.
  - [x] Running a claim that isn't waiting fails at `start_claim` and records no steps.
  - [x] The agent's tools are exactly the six above, with no tool to start a claim, record steps, sign off or list the queue.
  - [x] The command line with no argument works only the waiting claims, in queue order; with a claim id it works that claim alone; and it prints one line per claim.
  - [x] `model()` uses `openai/gpt-6-luna` at low effort by default and `MODEL_NAME` when set, as the skeleton's test already checks.
- [x] A smoke run on the real model, which costs a fraction of a cent: on a freshly seeded backend with `npm run dev` running, `uv run -m agent CLM-1001` prints one line with the claim id, decision, payout and status.
- [x] After that run, `curl -s localhost:8000/api/claims/CLM-1001 | jq '.status, .decision'` shows a status other than `waiting` or `in_progress`, a reason of two or three sentences and a section of the wording; and `curl -s localhost:8000/api/claims/CLM-1001/steps | jq -r '.[].text'` shows the reads of the claim, the policy, the history and the wording, the decision and the final message.
- [x] `npm run check:python` passes with coverage of at least 80%.

## Phase 4: The dashboard's look, layout and the live queue

**Builds**

- `dashboard/src/styles.css`: the brand's fonts from Google Fonts (linked in `index.html`), colors, and light and dark surfaces, following `prefers-color-scheme`. Status chips use the brand's order: Decided in Pine Green, Waiting in Sand Tan, In progress in Steel Navy, Waiting for sign-off in Ocean Blue. Rust Crimson is kept for alerts. Money looks like $1,250.00, and ids and amounts are in JetBrains Mono.
- `dashboard/src/api.ts`: typed fetch functions and types for the API, with no `any`.
- A header with the UnderCover name and a short tagline in Instrument Serif, and links to Queue and Instructions. Hash routing in `App.tsx`, and a small `usePolling` hook that refreshes every 2 seconds.
- The queue page: counts per status, then a table in queue order with the claim id, customer, type, amount claimed, status, decision and payout. Each row opens its claim.
- Playwright on its own ports with a fresh database, as in key decision 10. `vite.config.ts` reads `BACKEND_URL` for the `/api` proxy and defaults to port 8000. The skeleton's "Backend: up" page and its tests are replaced.

**Why now:** the look and the data layer are shared by every page, so they come before the claim page. Isolating the end-to-end tests now, before they start changing claims, keeps them repeatable.

**Success criteria**

- [x] Vitest tests pass: the queue renders claims in order with their status labels, money as $1,150.00 and the counts per status; it fetches again on its interval (with fake timers); and a failed fetch shows a message in place of the table.
- [x] End-to-end tests pass: the queue shows 25 claims in order, and its Waiting count matches the rows showing Waiting (the exact counts are checked in vitest, because the end-to-end tests share one database and run in parallel); clicking CLM-1001 opens `#/claims/CLM-1001`; and a claim started through the API shows "In progress" in the queue without a reload.
- [x] With `npm run dev` running and a claim started in the dev database, `npm run e2e` passes and that claim is still in progress in the dev database afterwards.
- [x] In the browser with the Playwright MCP server, in light mode: the page background is `#F4F3EF`, panels are white and rounded with no outline, headings and body text are in Instrument Sans, and claim ids and amounts are in JetBrains Mono. A screenshot looks like the brand, with no one-edge borders, no thin line across the top and no heavy gradients.
- [x] With dark mode emulated: the page background is `#0D1B2A`, panels are `#16283D` and text is Linen Mist.
- [x] The browser console shows no errors.
- [x] `npm run check:ts` and `npm run e2e` pass.

## Phase 5: The claim page, the agent's steps, sign-off and the instructions

**Builds**

- The claim page, `#/claims/<id>`: a header with the id, the customer and the status chip; the story; the items with their total; the documents; the policy (plan, add-ons, trip dates, travelers, purchase date); and the customer's earlier claims.
- A decision panel: approved, declined or referred, the payout, the two or three sentences of reasons, the policy section, the time, and the payment and sign-off once they happen.
- The agent's steps as a numbered timeline that refreshes while the claim is in progress. Tool calls show the tool and its inputs, and tool results are folded away behind a "Show result" toggle because some are long.
- Sign-off, shown only while a claim waits for it: a choice of handler and a "Sign off and pay $1,150.00" button.
- The instructions page, `#/instructions`: the agent's instructions as plain text, with nothing to edit.

**Why now:** with the queue, layout and data layer in place, this phase is the rest of what the spec says the team needs to see.

**Success criteria**

- [x] Vitest tests pass: the claim page renders the story, the items with their total, the documents, the policy and the history; the decision panel renders approve, decline and refer; payment and sign-off details appear once recorded; steps show in order with results folded; the sign-off form sends the chosen handler and refreshes the claim; and the instructions page shows the text with no input, text area or button.
- [x] End-to-end test, "the agent at work": after starting CLM-1004 and adding two steps through the API, its page shows "In progress" and both steps appear without a reload; after a decision through the API, it shows "Decided" with the reason and the section.
- [x] End-to-end test, "sign-off": after an approval of $1,150.00 on CLM-1002 through the API, its page shows "Waiting for sign-off"; a payment through the API returns 403; choosing Dana Whitfield and signing off in the page shows "Decided", "Paid $1,150.00" and "Signed off by Dana Whitfield"; and the queue shows CLM-1002 as decided.
- [x] End-to-end test: the instructions page shows the agent's instructions and nothing to edit.
- [x] In the browser with the Playwright MCP server: a decided claim's page and a claim waiting for sign-off look right in light and dark mode, and the console shows no errors.
- [x] `npm run check` passes.

## Phase 6: The pilot end to end on the real model

**Builds**

- No new features. The full queue runs on the real model, the problems that turn up are fixed in the instructions or the code, and the docs are finished.
- `docs/STATUS.md`: what's built and every command (`npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check`).

**Why last:** the earlier phases prove the wiring and the rules with stubs. This one proves the whole pilot works the way the head of claims operations will see it.

**Success criteria**

- [x] After `uv run -m backend.seed`, with `npm run dev` running, `uv run -m agent` works all 25 claims in queue order, printing one line per claim, for a few cents.
- [x] Afterwards `curl -s localhost:8000/api/claims | jq '[.[].status] | group_by(.) | map({(.[0]): length}) | add'` shows no `waiting` or `in_progress` claims. If any are left, the cause is fixed and the run repeated.
- [x] `curl -s localhost:8000/api/claims | jq '[.[] | select(.payout > 1000 and .status != "waiting_for_sign_off")] | length'` prints `0`, and none of those claims has a payment.
- [x] Every decided claim has a decision, a reason and a policy section, checked by looping `get_claim` over the queue with curl and jq.
- [x] In the browser with the Playwright MCP server: on a fresh seed, with CLM-1001's page open, `uv run -m agent CLM-1001` makes the steps appear one by one and the status move from Waiting to In progress to Decided, with no reload.
- [x] I read one approval, one decline and one referral (where the run makes them) against the policy wording and report anything that looks wrong. This is a spot check, not a score: scoring against `data/evals/` waits until you ask for it.
- [x] `uv run -m backend.seed` resets the queue to 25 waiting claims.
- [x] `docs/STATUS.md` describes the build and its commands.
- [x] `npm run check` passes, and I report its results.

---

## Not in this plan

- The claims manual, sign-in, real payments and messages to customers, as the spec says.
- Scoring the agent against `data/evals/`. Nothing opens that folder until you ask.
- Recovering a failed run. If a run fails partway, the claim stays in progress; `uv run -m backend.seed` resets the queue.
- A handler changing the agent's decision or refusing a sign-off. The spec asks only for the sign-off.

## Notes from the build

- **Step results name their tool.** The agent reads the claim's records in parallel, and the results come back in the order they finish, not the order they were called. A result step reads `get_policy: {...}`, so the dashboard can say which tool each result came from.
- **The model client retries up to 10 times.** The first full queue run stopped at the fourth claim, because OpenRouter limits new accounts to 20 requests a minute for `openai/gpt-6-luna`. With 10 retries the client's backoff rides out the minute, and the full queue then ran in about five minutes.
- **The instructions were tuned on real runs.** The agent now reads the claim on its own before the policy and the history, after it had guessed a customer id. It also finishes with a plain line without Markdown.
- **The end-to-end count check changed.** It now checks that the queue's Waiting count matches the rows, rather than an exact 25, because the end-to-end tests share one database and run in parallel. Vitest checks the exact counts.
- **The full queue run on `openai/gpt-6-luna`:** 15 approvals (3 over $1,000, waiting for sign-off, with no payment), 6 declines and 4 referrals. Every approval within the limit was paid exactly its payout, and no run tried a blocked payment. One reason (CLM-1012) addresses the customer as "you" although reasons are for handlers, which is worth tightening in the instructions.
