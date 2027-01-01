# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`:

- a backend that holds the claims queue and enforces the rules
- the UnderCover Agent, which works a claim through the backend's API
- a dashboard where handlers see the queue, read each claim and its decision, watch the agent step by step, sign off large payouts and read the agent's instructions

It builds on the hello-world skeleton in `docs/STATUS.md` and adds no new dependencies: everything it needs is already in `pyproject.toml` and `package.json`.

## Design decisions

**1. The backend enforces the $1,000 rule, not the prompt.** The spec says the payment must be blocked "even if the agent tries to pay", so it can't rely on the agent following its instructions. The agent can call `pay_claim` at any time, and the backend refuses any payment over `payout_approval_limit` in `data/company.json` until a handler has signed off. The payments table has the claim id as its primary key, so a claim can never be paid twice, even if the agent and a handler act at the same moment.

**2. The agent sees only the API, and only its own claim.** The agent has no file access. Its tools are thin wrappers over backend operations, and its instructions are served by the backend too. The tools are created for each run with the claim id already bound in, so the model can't read or pay a different claim by passing the wrong id. The customer tool passes the agent the customer's claim history and leaves out the address, phone, email and date of birth, which no rule in the wording needs.

**3. The answer key can't reach the agent.** The backend seeds from a fixed list of files in `data/` and never reads `data/evals/` or `data/security/`. The security claim CLM-1901 stays out of the queue. `claims_manual.md`, `knowledge.json` and `policy_wording_short.md` aren't loaded either: the spec says the agent works from the full policy wording alone. Tests check all of this.

**4. Claim states.** The seed data marks every claim `open`. The backend uses the four states the team asked for:

| State | Label on screen | Meaning | Color |
|---|---|---|---|
| `waiting` | Waiting | In the queue, not started | Sea Green |
| `in_progress` | In progress | The agent is working on it, or approved it and hasn't paid yet | Marigold |
| `waiting_for_sign_off` | Waiting for sign-off | Approved with a payout over $1,000; the payment waits for a handler | Coral |
| `decided` | Decided | Declined, referred, or approved and paid | Cerulean |

The colors follow `docs/BRAND.md`'s order for four things side by side, with darkened text where the color sits behind small text on a light background.

**5. The harness records the steps, not the model.** To show "what the agent is doing, step by step", `run` streams the agent (`agent.stream(..., stream_mode="updates")`) and posts each new message to the backend as a step: each tool call with its arguments, each tool result, and the final reply. Because the harness records them, the model can't skip or invent steps. Streaming needs no callbacks or middleware; the harness itself is the subject of a later build.

**6. Recovering from a failed run.** If a run stops partway, for example because a model call fails, the claim stays `in_progress` with its steps so far. `uv run -m agent` works only `waiting` claims, and `uv run -m agent CLM-1001` also resumes a claim that is `in_progress`. A decision can be recorded, or replaced, only while the claim is `in_progress`. Once a claim is waiting for sign-off or decided, nothing the agent does can change it.

**7. Storage.** SQLite through Python's built-in `sqlite3`, with one connection for each request and the nested claim, policy and customer records kept as JSON columns. The database path comes from `UNDERCOVER_DB`, read when a connection opens. The default is `undercover.db` at the repo root, which is git-ignored. Tests and Playwright each use their own database. `uv run -m backend.seed` rebuilds the database from `data/`, and the backend seeds an empty database on startup.

**8. Queue order** is the order of `data/claims.json`, CLM-1001 to CLM-1025, which is not the order of submission dates. Each claim's position is stored when it is seeded.

**9. Money.** Amounts are JSON numbers rounded to cents when they arrive, and a payment must equal the approved payout to the cent. The dashboard shows money as $1,250.00.

**10. The dashboard** has three screens behind a small hash router written in the app (`#/`, `#/claims/CLM-1001`, `#/instructions`), rather than a routing library. Each screen polls every two seconds, so the queue and a claim update while the agent works in another terminal. The instructions show as plain preformatted text, so no markdown library is needed.

## The API

Every operation has an `operation_id`, a one-line docstring, Pydantic models for its body and response, and no optional inputs.

| Method and path | `operation_id` | Used by |
|---|---|---|
| `GET /api/health` | `health` | dashboard |
| `GET /api/claims` | `list_claims` | dashboard, agent CLI |
| `GET /api/claims/{claim_id}` | `get_claim` | dashboard, agent |
| `GET /api/claims/{claim_id}/policy` | `get_policy` | dashboard, agent |
| `GET /api/claims/{claim_id}/customer` | `get_customer` | dashboard, agent |
| `GET /api/policy-wording` | `get_policy_wording` | agent |
| `GET /api/instructions` | `get_instructions` | dashboard, agent |
| `GET /api/handlers` | `list_handlers` | dashboard |
| `POST /api/claims/{claim_id}/start` | `start_claim` | agent harness |
| `POST /api/claims/{claim_id}/steps` | `record_step` | agent harness |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | dashboard |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | agent |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | agent |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off` | dashboard |

- `list_claims` returns, in queue order, each claim's id, summary, type, submitted date, amount claimed, state, and its decision and payout if it has one.
- `get_claim` returns the full claim (story, items, documents) with its state, decision, sign-off and payment.
- `get_policy` returns the policy with its plan's limits and its add-ons in full, from `plans.json`.
- `get_customer` returns the customer with their earlier claims.
- `start_claim` moves a `waiting` or `in_progress` claim to `in_progress`; for any other state it returns 409.
- `record_step` takes `thread_id`, `kind` (`tool_call`, `tool_result` or `message`) and `text`.
- `record_decision` takes `decision` (`approve`, `decline` or `refer`), `payout`, `reasons` and `policy_section` (such as "5. Baggage and Personal Effects"). It needs the claim to be `in_progress` (409 otherwise). A decline or refer needs a payout of 0, and an approve a payout above 0 (422 otherwise). A decline or refer moves the claim to `decided`. An approve over the limit moves it to `waiting_for_sign_off`. An approve at or under the limit stays `in_progress` until it is paid.
- `pay_claim` takes `amount`. It returns 409 unless the claim has an unpaid approve for exactly that amount. It returns 403, with a message that a handler must sign off, if the payout is over the limit and nobody has signed off. A payment moves the claim to `decided`.
- `sign_off` takes `handler_id`. It returns 409 unless the claim is `waiting_for_sign_off`, and 404 for an unknown handler. It returns 403 for a handler without `can_approve_over_limit`. It records the sign-off, makes the payment and moves the claim to `decided`. The sign-off releases the payment in the same step, so a handler doesn't need to click twice.

## Phase 1: The database and the read API

Build `backend/db.py` (connection, schema, seed), `backend/seed.py` (the `uv run -m backend.seed` command), `backend/models.py` (Pydantic models) and the read operations in `backend/main.py`: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `get_instructions` and `list_handlers`. Add `backend/instructions.md` with a placeholder for Phase 3, and add `*.db` to `.gitignore`. Pytest uses a fixture that points `UNDERCOVER_DB` at a fresh seeded database in a temporary folder.

Success criteria:

- [x] `uv run -m backend.seed` prints "Seeded 25 claims", and `git status` does not list the database file
- [x] `GET /api/claims` returns 25 claims, CLM-1001 to CLM-1025 in that order, all `waiting`
- [x] `GET /api/claims/CLM-1001` returns Maya Patel's story, its 3 items and 4 documents, with no decision, sign-off or payment
- [x] `GET /api/claims/CLM-1009/policy` returns the Premium plan's limits, its $50 deductible and the Electronics Plus add-on with its $1,200 limit
- [x] `GET /api/claims/CLM-1001/customer` returns Maya Patel with her earlier claim CLM-0412
- [x] `GET /api/claims/CLM-9999` and `GET /api/claims/CLM-1901` return 404
- [x] `GET /api/policy-wording` returns the text of `data/policy_wording.md`, and `GET /api/handlers` returns the 3 handlers
- [x] A test confirms the seed's file list has nothing under `data/evals/` or `data/security/`. Another fetches every claim, policy and customer through the API and finds none of the answer key's fields (`failure_class`, `difficulty`, `needs`, from `data/README.md`) and no CLM-1901.
- [x] A test walks `app.openapi()`: every operation has an `operationId` and a one-line description, and no parameter or body field is optional
- [x] `npm run check:python` passes, with coverage at or above 80%

## Phase 2: Decisions, payments and the sign-off rule

Add `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off`, with the rules in the API section. These are the rules the spec cares most about, so each one gets a test.

Success criteria:

- [x] `start_claim` on a waiting claim gives `in_progress`; on a decided claim it gives 409
- [x] Steps recorded with `record_step` come back from `list_steps` in the order they were recorded, each with its thread id, kind, text and time
- [x] Decline with payout 0 moves the claim to `decided`; decline with payout 50 returns 422; any decision on a `waiting` claim returns 409
- [x] Approve $420.00, then `pay_claim` 420.00: the claim is `decided` and the payment is recorded
- [x] `pay_claim` with 400.00 against an approve of $420.00 returns 409; paying a second time returns 409
- [x] Approve $1,250.00: the claim is `waiting_for_sign_off`, `pay_claim` 1250.00 returns 403, and no payment is recorded
- [x] `sign_off` as HND-01 on that claim records Dana Whitfield, records a payment of $1,250.00 and moves the claim to `decided`
- [x] `sign_off` on a claim that isn't waiting for sign-off returns 409; an unknown handler returns 404
- [x] An approve of exactly $1,000.00 is paid without sign-off
- [x] Recording a new decision on a claim that is waiting for sign-off returns 409
- [x] `npm run check:python` passes

## Phase 3: The UnderCover Agent

Replace the hello-world agent:

- `agent/tools.py`: `make_tools(claim_id)` returns six tools bound to that claim: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. A tool returns the backend's reply, including a refusal such as the 403, as text for the model to read. It doesn't raise.
- `agent/main.py`: `run(claim_id, thread_id)` fetches the instructions from `get_instructions`, calls `start_claim`, streams `create_agent` and records each step, then returns the final reply. The model choice stays as it is.
- `agent/__main__.py`: `uv run -m agent` works every `waiting` claim in queue order, and `uv run -m agent CLM-1001` works one claim. Each run gets a new thread id. After each claim it prints one line with the claim, its state, the decision and the payout, and it says so when a run ends without a decision.
- `backend/instructions.md`: the agent's instructions, covering:
  1. Read the claim, the policy, the customer's claim history and the policy wording before deciding.
  2. Decide by the wording only: check the trip dates, the 90-day filing window, the waiting periods, the exclusions and the documents each section asks for.
  3. Approve, decline or refer. Refer when a document the wording asks for is missing, or when the claim needs a person's judgment.
  4. Work out the payout as section 10 sets out: the eligible amount of each item with the per-item limits, less what others have paid, less the deductible where it applies, capped at the benefit's maximum. Payouts are in US dollars, to the cent.
  5. Record the decision with two or three sentences of reasons and the policy section relied on.
  6. If the claim is approved, pay the payout. If the payment is refused because a handler must sign off, stop there.

Success criteria:

- [x] With a stub model scripted to call the tools, `run("CLM-1001", ...)` reads the claim, policy, history and wording, approves $420.00, pays it, and the claim is `decided` (pytest against the app through `TestClient`)
- [x] With a stub model that approves $1,250.00 and then calls `pay_claim`, the model receives the refusal as a tool result, no payment is recorded, and the claim is `waiting_for_sign_off`
- [x] The steps recorded for a stubbed run are, in order, each tool call, each tool result and the final message, all under the run's thread id
- [x] `get_claim_history` gives the model the earlier claims and none of the customer's contact details or date of birth
- [x] The tools act only on their bound claim: no tool takes a claim id
- [x] The CLI, with a stub model, works the waiting claims in queue order and skips decided ones; given one claim id it works just that claim
- [x] The model is `openai/gpt-6-luna` with low reasoning effort by default, and `MODEL_NAME` when set (the existing test is kept)
- [x] `npm run check:python` passes

## Phase 4: The dashboard

Build the three screens in `dashboard/src/`, split across small files to stay within the lint rules. The plan is `api.ts` and `types.ts` for the typed fetches, a `usePolling` hook, a `Router` component, one file for each screen, and `styles.css`.

Brand: Instrument Sans, Instrument Serif (for the tagline) and JetBrains Mono (for ids and amounts) from Google Fonts. Light and dark mode follow the system setting, panels are rounded with no outlines, and labels are short and plain.

- **Queue**: four tiles with the number of claims in each state, then a table of claims. Each row has the claim id as a link, the summary, the type, the submitted date, the amount claimed, the state and the decision with its payout.
- **Claim**: the claim id, state and summary at the top, then the decision panel (decision, payout, reasons, policy section, sign-off and payment, or "Not decided yet"). Then the story, the items with their total, the documents, the policy and plan (plan, add-ons, trip dates, trip cost, travelers, the limits), and the customer and their earlier claims. Phase 5 adds the steps and the sign-off form.
- **Instructions**: the agent's instructions, read only.

Success criteria:

- [x] Vitest tests with a stubbed `fetch` cover each screen: the queue shows claims, state counts and payouts as $1,250.00; the claim shows its story, items and decision; the instructions screen shows the text with no input or button; an unknown claim shows "Claim not found"
- [x] `npm run check:ts` passes: Prettier, ESLint, strict `tsc` with no `any`, and Vitest coverage at or above 80%
- [x] With `npm run dev` running, the Playwright MCP shows the queue with 25 waiting claims in order, and CLM-1001 opens with Maya Patel's story, items and receipts and the Premium plan. The instructions screen shows the instructions.
- [x] Playwright MCP screenshots in light and dark mode show the brand fonts, the state colors and readable text

## Phase 5: Live steps, sign-off and end-to-end tests

- On the claim screen, the agent's steps appear as a timeline grouped by run. A tool call shows its name and arguments; a tool result shows its first lines, with the rest behind a "Show all" toggle.
- A claim waiting for sign-off shows its payout, a line saying the payment waits for a handler's sign-off, and a form with a handler picker and a "Sign off and pay" button.
- Playwright gets its own backend and dashboard on ports 8001 and 5174, with `UNDERCOVER_DB` pointing at `e2e/undercover-e2e.db`, reseeded each time it starts. It doesn't reuse a server, and its Vite runs with `--bypass-lock` so it can run beside `npm run dev`. The tests can never change the database you're working with in `npm run dev`. The Vite proxy reads its backend address from the environment so it can point at 8001.
- The end-to-end tests play the agent's part through the API with Playwright's `request` fixture, so they never call a model. Each test uses a different claim.

Success criteria:

- [x] e2e: the queue shows 25 claims, and its state counts update after a claim is decided through the API
- [x] e2e: steps posted through the API appear on the claim screen in order, without a reload
- [x] e2e: after an approve of $1,250.00 through the API, the claim shows "Waiting for sign-off". A payment through the API returns 403. Signing off as Dana Whitfield in the dashboard shows the claim decided and the $1,250.00 payment.
- [x] e2e: a declined claim shows its reasons and policy section, and no sign-off form
- [x] e2e: the instructions screen shows the instructions, and the existing health test still passes
- [x] Vitest covers the steps timeline, the "Show all" toggle and the sign-off form
- [x] `npm run check` passes in full, and `npm run dev` still uses `undercover.db` on port 8000

## Phase 6: A live run and the docs

Run the real agent to see the pilot end to end, then bring `docs/STATUS.md` up to date. This is the only phase that calls a model: a few claims on `openai/gpt-6-luna` cost a few cents. With `MODEL_NAME=openrouter/free` it costs nothing, though some free models handle tool calls less reliably.

Success criteria:

- [x] `uv run -m backend.seed`, then `uv run -m agent CLM-1001` with the real model, prints a decision. The claim has a payout, two or three sentences of reasons and a policy section.
- [x] With `npm run dev` running, the Playwright MCP shows CLM-1001's steps appearing while the agent works, and the decision once it is done
- [x] The agent is run on CLM-1008 and CLM-1015, the two largest trip claims. If it approves either over $1,000, that claim ends `waiting_for_sign_off` with no payment, and signing off in the dashboard pays it. (It referred CLM-1008 and declined CLM-1015, so it was also run on CLM-1003. It approved $3,750.00 and tried to pay, the backend refused, and signing off as Dana Whitfield in the dashboard paid it.)
- [x] `docs/STATUS.md` describes what is built and how to run it: `uv sync`, `npm install`, `npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001` and `npm run check`
- [x] `npm run check` passes in full

## Not in this plan

From the spec: the claims manual, sign-in, real payments and messages to customers. Measuring the agent's accuracy against `data/evals/` comes later, and this plan never opens that folder. Starting the agent from the dashboard isn't asked for; the agent runs from the command line.
