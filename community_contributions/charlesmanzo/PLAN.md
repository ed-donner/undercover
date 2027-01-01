# Plan: the claims pilot

Approved. I build the phases in order and tick off each criterion as I check it.

## Approach, and why
- The backend holds all the data and enforces every rule. It uses SQLite, seeded from `data/` but never `data/evals/`, so the agent and the dashboard see the same records.
- The $1,000 rule is enforced in the backend's `pay_claim`, not in the prompt. It refuses any payment over the limit, so the agent can't pay one even if it tries. A handler's sign-off releases the payment.
- The agent's instructions are `backend/instructions.md` plus the full policy wording. The backend serves them, so the agent reads exactly what the dashboard shows. There's no claims manual.
- The agent has five tools, each a thin call to the API: `get_claim`, `get_policy`, `get_customer_history`, `record_decision` and `pay_claim`.
- `run(claim_id, thread_id)` streams the agent and posts each step (tool call, result, reply) to the backend, tagged with the thread id. The dashboard polls for new steps.
- A claim's status is waiting, in_progress, waiting_for_sign_off or decided. The seed data's `open` becomes waiting, and queue order is claim id order.
- I use the standard `sqlite3` module and `fetch`, with no ORM or router library. That's the simplest thing that works.
- The e2e tests run their own backend, database and dashboard on other ports, so they never touch your dev data.

## Phase 1: Backend data and read operations
Builds: seeding from `data/` into `backend/undercover.db` (gitignored, with its path in `UNDERCOVER_DB`), and `npm run reset` to reseed. It adds six read operations: `list_claims`, `get_claim`, `get_policy`, `get_customer_history` (the claim history only, with no contact details), `list_handlers` and `get_instructions`.
- [x] `uv run pytest backend` passes. It covers each operation and the 404 for an unknown id.
- [x] A test proves that seeding never opens anything under `data/evals/`.
- [x] `GET /api/claims` returns 25 claims in queue order, all waiting.
- [x] `GET /api/claims/CLM-1001` returns the claim's story, items and documents.
- [x] `GET /api/instructions` returns the instructions and the policy wording, without the claims manual.
- [x] `/openapi.json` gives every operation an operation_id and a one-line description, and every input is required.

## Phase 2: Backend decisions, payments and sign-off
Builds: six more operations. `start_claim`, `add_step` and `list_steps` handle a run. `record_decision` takes the decision, payout, reason and policy section; the payout is required, and it's $0 for a decline or a refer. `pay_claim` takes the amount, and `sign_off` takes a handler id. An approval over $1,000 goes to waiting_for_sign_off; every other decision goes to decided.
- [x] Tests cover every status change, and `start_claim` refuses a claim that's decided or waiting for sign-off.
- [x] Paying $1,250.00 before sign-off returns 403 and records nothing. The claim stays waiting_for_sign_off.
- [x] A payment is refused when the claim was declined or referred, when the amount differs from the approved payout, and when the claim is already paid.
- [x] A sign-off records the handler, pays the payout and marks the claim decided.
- [x] A curl walk-through on CLM-1001 ends with the claim decided and paid: start it, add a step, approve $420.00, then pay.
- [x] `npm run check:python` passes with coverage of at least 80%.

## Phase 3: The UnderCover Agent
Builds: the five tools; `run()`, which fetches the instructions, starts the claim and posts steps as it streams; and `agent/__main__.py` for `uv run -m agent` and `uv run -m agent CLM-1001`. The instructions tell the agent to work in this order:
1. Read the claim, the policy, the claim history and the wording.
2. Check the cover, waiting periods, exclusions, limits and deductible.
3. Decide, and work out the payout.
4. Explain the decision in two or three sentences, citing the policy section.
5. Record the decision, then pay if it approved the claim.

Success criteria:
- [x] Stub-model tests run a whole claim through the real API: the tools are called, the steps are posted, the decision is recorded and the payment is made.
- [x] In a stub-model test, the agent tries to pay $1,250.00. The tool returns the refusal, and the claim stays waiting_for_sign_off.
- [x] CLI tests: with no argument, the agent works only the waiting claims, in queue order; with an id, it works that one claim.
- [x] Live: `uv run -m agent CLM-1001` records and prints a decision with a payout, a reason and a policy section. I check that decision against the wording.
- [x] Live: the steps for CLM-1001 show each tool call, in order.

## Phase 4: Dashboard, the queue and the claim
Builds: the brand's fonts and colors, in light and dark mode. The queue page shows counts by status and a colored badge on each claim. The claim page shows the story, items, documents, policy, history, decision, reason, section, payout and payment state.
- [x] `npm run check:ts` passes, with vitest covering the queue, the claim page and each status at 80% or more.
- [x] Playwright MCP: the queue shows 25 claims and the counts, and opening CLM-1001 shows its decision and reasons.
- [x] Playwright MCP: screenshots in light and dark mode follow BRAND.md: the fonts, the colors, no edge borders, and amounts like $1,250.00.

## Phase 5: Dashboard, live steps, sign-off and the instructions
Builds: the claim page polls for steps every 2 seconds while the claim is in progress. A claim waiting for sign-off gets a panel with a handler picker. The instructions get their own read-only page.
- [x] Vitest: polling stops once the claim is decided, a sign-off sends the handler and then shows the claim as paid, and the instructions page has no way to edit them.
- [x] Playwright MCP: while `uv run -m agent CLM-1002` runs, its steps appear on the claim page.
- [x] Playwright MCP: on a claim set up through the API as approved for $1,250.00, I sign off as Dana Whitfield, and the claim shows as decided and paid.

## Phase 6: End to end, the full queue and handover
Builds: the Playwright tests, run on their own ports with a fresh database. The proxy's target in the Vite config comes from an environment variable. `docs/STATUS.md` gets the run commands.
- [x] e2e tests cover four things: the queue, a decision set up through the API, a sign-off that releases the payment, and the instructions page.
- [x] e2e passes while `npm run dev` is running, and the dev database is unchanged afterwards.
- [x] `npm run reset`, then `uv run -m agent`, works the whole queue. Every claim ends decided or waiting_for_sign_off, and nothing over $1,000 is paid.
- [x] Playwright MCP: the dashboard shows the finished queue.
- [x] STATUS.md lists `npm run dev`, `npm run reset`, `uv run -m agent`, `uv run -m agent CLM-1001` and `npm run check`.
- [x] `npm run check` passes in full.

## Changed while building
- Phase 5 changed how a claim ends, compared with Phase 2. `record_decision` now leaves the claim in progress, and a new operation, `finish_claim`, ends the agent's run. It moves the claim to decided or waiting_for_sign_off, or back to waiting if the agent recorded no decision. `run()` calls it last. The agent pays after it decides, so a claim marked decided at the decision made the dashboard stop following it before the payment and the final steps arrived. The $1,000 rule is unchanged.

## Not in this plan
- Scoring the agent against `data/evals/`, which I won't open unless you ask
- The claims manual, sign-in, real payments, messages to customers, and checkpointing or memory
