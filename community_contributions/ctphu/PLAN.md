# Plan: the claims pilot

The pilot from `docs/SPEC.md`: a backend that holds UnderCover's records and enforces the payment rule, the UnderCover Agent that works the queue through that backend, and a dashboard where the claims team watches it.

## How it fits together

```
dashboard (React)  ──polls──▶  backend (FastAPI + SQLite)  ◀──HTTP──  UnderCover Agent (create_agent)
                                     │                                         │
                          seeded from data/ (never data/evals/)          OpenRouter model
```

- **The backend is the only thing that touches the data.** It seeds a SQLite database from `data/` and serves everything over the API. The agent and the dashboard read the same records the same way. This is what the tech stack asks for ("reaches claims and its instructions only through the backend's API"), and it means the rules live in one place.
- **The payment rule is enforced by the backend, not the prompt.** The agent is told about the $1,000 limit, but the payment operation refuses an over-limit payment whatever the agent does. The spec says the block must hold "even if the agent tries to pay", and a prompt can't promise that.
- **The agent reports its steps as it works.** The agent streams its run and posts each step (a tool call, a tool result, its final reply) to the backend. The dashboard polls for them, so a handler can watch a claim being worked.
- **The agent's instructions are served by the backend.** They're stored in `backend/instructions.md`. The backend combines them with `data/policy_wording.md`, and that combined text is the agent's system prompt. The dashboard shows the same text, read only, so the team sees exactly what the agent reads.

## Decisions for review

1. **Claim states.** The four states in the spec map to `waiting`, `in_progress`, `awaiting_signoff` and `decided`. A referred or declined claim is `decided`, because the agent's decision is final for the pilot. An approval of $1,000 or less is `decided` once recorded, and the agent then pays it. An approval over $1,000 is `awaiting_signoff`, and its payment is refused.
2. **No sign-off action yet.** The spec asks the system to hold the payment until a handler signs off, but it doesn't ask for a sign-off screen. Claims over $1,000 therefore stay at "Waiting for sign-off" in the pilot. Signing off is left for a later build. Tell me if you want a sign-off operation now.
3. **The payment rules close loopholes, not just the limit.** A payment is refused (403) if the claim is waiting for sign-off or the amount is over $1,000. A payment is also refused (409) unless the claim has an approval, the amount equals the approved payout and the claim isn't already paid. Without these checks, an agent could approve $3,800 and then pay it in $900 pieces.
4. **The agent's tools are scoped to its claim.** `decide_claim` and `pay_claim` act only on the claim being worked, because the claim id is fixed when the tools are made. If a claim's story tries to steer the agent toward another claim, the agent has no way to act on it.
5. **Customer data is minimized.** `get_customer` returns the name, the customer-since date and the claim history. These are what deciding a claim needs. The email, phone, address and date of birth stay in the database and never go to the model or the screens.
6. **The policy wording goes in the system prompt.** The wording isn't fetched with a tool, because `data/README.md` notes that it is short enough to fit in a prompt and the agent needs it for every claim. The pilot uses the full `policy_wording.md`.
7. **The end-to-end tests get their own servers.** Playwright starts its own backend on port 8001, with a fresh database in the temp folder, and its own dashboard on port 5174. The tests act as the agent through the API, so they need a known starting state. They also must not write fake decisions into the database you use with `npm run dev`. This needs only `vite.config.ts` reading `BACKEND_URL` and a change to `playwright.config.ts`.
8. **No new dependencies.** SQLite comes from Python's standard library, and the dashboard routes by URL hash (`#/claims/CLM-1001`) with a small hook instead of a router library.

## Not in the pilot

These are out of scope by the spec or the brief, or belong to later builds: the claims manual, `data/knowledge.json`, sign-in, real payments, messages to customers, a sign-off action and scoring against `data/evals/`. The security claim in `data/security/` stays out of the queue too.

## Before implementing: three fixes to the environment

I ran `npm run check` on the skeleton, and it isn't green yet in this Codespace. These three fixes need your go-ahead:

- [x] **Ruff picks up `community_contributions/`.** The contribution `community_contributions/msr_sajid/` has its own `pyproject.toml`. Ruff treats that folder as a separate project, so the root `include` doesn't reach it. Its three unformatted files fail `npm run check:python`, and with it the pre-commit hook. The proposed fix is one line in `pyproject.toml` under `[tool.ruff]`: `extend-exclude = ["community_contributions"]`. I tested it on a scratch copy, and `ruff format --check` then passes. `docs/PROCESS.md` says to ask before excluding files from a check. This keeps the check to `backend/` and `agent/`, which is what `include` already intends.
- [x] **Chromium's system libraries are missing.** The Playwright test fails to launch the browser (`libatk-1.0.so.0: cannot open shared object file`). The fix is `npx playwright install-deps chromium`, which installs Linux packages with `sudo apt-get`.
- [ ] **The Playwright MCP server isn't configured.** `docs/PROCESS.md` asks for pages to be checked in the browser with it. Add it with `claude mcp add playwright -- npx @playwright/mcp@latest`, then restart Claude Code. *Not added during the build: the browser checks below were made with Playwright scripts that load each page and take screenshots, in place of the MCP server.*

## Phase 1: The records in the backend

Builds the database and the read side of the API, so the agent and the dashboard have something to read.

- `backend/db.py`: the SQLite schema and `seed()`, which rebuilds the database from `claims.json`, `policies.json`, `customers.json` and `plans.json`. Nested fields (items, documents, trip, travelers, add-ons, earlier claims) are stored as JSON text. Each claim keeps its place in the queue, which is its order in `claims.json`, and starts as `waiting`. The database is `backend/undercover.db`, or the path in `UNDERCOVER_DB`, which the tests use. It is already ignored by git (`*.db`).
- When the backend starts, it seeds the database if the file doesn't exist. `npm run seed` (`uv run -m backend.seed`) resets it to `data/` at any time.
- `backend/instructions.md`: the agent's instructions. They cover its role and the order of work: read the claim, the policy and the history. They tell it to check the claim against the wording (the trip dates, the 90-day filing window, waiting periods, exclusions, the documents required) and to work out the payout as section 10 says. It then records the decision with two or three sentences of reasons and the policy section, and pays an approval. The instructions say when to refer: a required document is missing, or the wording leaves it to judgment. They also say that payouts over $1,000 wait for a handler.
- Read operations, each with an `operation_id`, a one-line docstring and a Pydantic response model:
  - `GET /api/claims` `list_claims`: the queue in order, with the customer's name, type, dates, amount claimed, status, decision and payout
  - `GET /api/claims/{claim_id}` `get_claim`: the claim in full, with its decision and payment
  - `GET /api/policies/{policy_id}` `get_policy`: the policy with its plan's limits
  - `GET /api/customers/{customer_id}` `get_customer`: the name, customer-since date and claim history
  - `GET /api/instructions` `get_instructions`: the agent's system prompt, which is `instructions.md` followed by the policy wording

Success criteria:

- [x] `uv run pytest -q` passes, with tests for seeding, every read operation and a 404 for an unknown claim, policy or customer
- [x] A test records every file `seed()` opens and confirms that none is under `data/evals/` or `data/security/`
- [x] `curl -s localhost:8000/api/claims` returns 25 claims in order, CLM-1001 to CLM-1025, all `waiting`, and none is CLM-1901
- [x] `curl -s localhost:8000/api/claims/CLM-1001` returns the story, three items, four documents and `"status": "waiting"`
- [x] `curl -s localhost:8000/api/policies/POL-2001` returns the Premium plan with `"deductible": 50.0` among its limits
- [x] `curl -s localhost:8000/api/customers/CUS-3001` returns Maya Patel's earlier claim CLM-0412 and no email, phone, address or date of birth
- [x] `curl -s localhost:8000/api/instructions` returns the instructions followed by the heading `# UnderCover Travel Insurance: Policy Wording`
- [x] `npm run seed` resets a changed database to 25 waiting claims
- [x] `/docs` on the backend lists each operation with its `operation_id`, and no operation has an optional input
- [x] `npm run check:python` passes, coverage is at least 80%, and `docs/STATUS.md` is updated

## Phase 2: The workflow and the sign-off rule

Builds the write side of the API: starting a claim, recording steps, deciding and paying. Every business rule is enforced and tested here, before any model is involved.

- `POST /api/claims/{claim_id}/start` `start_claim` with `{thread_id}`: moves the claim to `in_progress` and records a "Started" step with the thread id. This works from `waiting`, and also from `in_progress`, so you can rerun a claim whose run stopped halfway. A decided claim gives 409.
- `POST /api/claims/{claim_id}/steps` `add_step` with `{thread_id, kind, content}`, where kind is `thinking`, `tool_call`, `tool_result` or `reply`. `GET /api/claims/{claim_id}/steps` `list_steps` returns the steps in order.
- `POST /api/claims/{claim_id}/decision` `decide_claim` with `{decision, payout, reasons, policy_section}`. It needs `in_progress` and gives 409 otherwise. The payout must be 0 unless the decision is `approve` (422). It sets `decided`, or `awaiting_signoff` for an approval over the limit from `data/company.json`.
- `POST /api/claims/{claim_id}/payment` `pay_claim` with `{amount}`. It gives 403 with "A payout over $1,000.00 needs a handler's sign-off" when the claim is waiting for sign-off or the amount is over the limit. It gives 409 when the claim isn't approved, the amount isn't the approved payout or the claim is already paid. Otherwise it records the payment. No money moves.

Success criteria:

- [x] `uv run pytest -q` passes, with a test for every rule above, including:
  - [x] Approving $420.00 gives `decided`, and paying $420.00 records the payment
  - [x] Approving $1,500.00 gives `awaiting_signoff`. Paying $1,500.00 then gives 403, so does paying $900.00, and the claim has no payment
  - [x] Paying a declined claim, paying the wrong amount and paying twice each give 409
  - [x] Deciding a waiting or decided claim gives 409, and declining with a payout gives 422
  - [x] Starting a decided claim gives 409, and starting an in-progress claim again works
- [x] Against the running backend, `curl` calls to start CLM-1003, approve $3,800 and pay $3,800 return 200, 200 and 403 with the sign-off message, and `get_claim` then shows `awaiting_signoff` and no payment
- [x] `npm run check:python` passes, and `docs/STATUS.md` is updated

## Phase 3: The UnderCover Agent

Builds the agent on LangChain's `create_agent`. It reaches everything through the backend, posts its steps as it works and runs from the command line.

- `agent/tools.py`: `make_tools(claim_id)` returns five tools that call the API: `get_claim()`, `get_policy(policy_id)`, `get_customer(customer_id)`, `decide_claim(decision, payout, reasons, policy_section)` and `pay_claim(amount)`. A refusal from the backend, such as the 403 for sign-off, comes back to the model as text, so it can see that the payment is held and finish the claim.
- `agent/main.py`: `run(claim_id, thread_id)` starts the claim and fetches its system prompt from `GET /api/instructions`. It streams the agent with `stream_mode="updates"`, posts each model turn and tool result as a step, and returns the final reply. The model is unchanged: `openai/gpt-6-luna` with low reasoning, or `MODEL_NAME`.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order, each on a new thread id, and `uv run -m agent CLM-1001` works one claim. Each claim prints one line, such as `CLM-1001  approve  $420.00  decided`. If the backend isn't running, the command says so in one line instead of a traceback.

Success criteria:

- [x] `uv run pytest -q` passes, with agent tests that use a stub model against the real backend app on a test database:
  - [x] A scripted run on CLM-1001 calls all five tools, leaves the claim `decided` and paid, and posts every step in order
  - [x] A scripted approval over $1,000 that then tries to pay gets the refusal text back, and the claim ends `awaiting_signoff` with no payment
  - [x] The CLI works one claim, works the queue (only waiting claims, in order) and reports a backend that isn't running
- [x] With `npm run dev` running, `uv run -m agent CLM-1001` on the live model prints one line and leaves CLM-1001 `decided`. Its reasons are two or three sentences and it has a policy section. *Run with `MODEL_NAME=openrouter/free`: the OpenRouter key has no credit, and `openai/gpt-6-luna` stopped with a 402 after four calls*
- [x] `curl -s localhost:8000/api/claims/CLM-1001/steps` shows the run step by step: started, the tool calls with their results, and the final reply
- [x] `npm run check:python` passes, and `docs/STATUS.md` has the agent commands

## Phase 4: The dashboard, the queue and the instructions

Builds the dashboard's frame in UnderCover's brand, with the queue and the read-only instructions.

- `index.html` loads Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts. `styles.css` sets the brand colors as CSS variables for light and dark mode (`prefers-color-scheme`): rounded panels with no outline, and numbers and ids in JetBrains Mono.
- `api.ts` and `types.ts` hold typed calls for every read operation, with no `any`. `format.ts` formats money ($1,250.00), dates and claim types. `useHashRoute` handles `#/`, `#/claims/:id` and `#/instructions`, and `usePolling` refreshes every two seconds.
- The header has the UnderCover name and links to the Queue and the Agent instructions. A Raspberry notice appears only when the backend isn't responding.
- The queue page has four tiles with the count in each state. Below them is a table of the claims in queue order: the claim id (a link), customer, type, submitted date, amount claimed, a status badge, the decision and the payout. Each state badge has its own brand color: Waiting in Cerulean, In progress in Marigold, Waiting for sign-off in Coral and Decided in Sea Green.
- The instructions page says it's read only and shows the agent's system prompt exactly as the agent reads it.
- The end-to-end tests run on their own servers (see Decision 7). `e2e/health.spec.ts` is replaced by `e2e/queue.spec.ts` and `e2e/instructions.spec.ts`.

Success criteria:

- [x] `vitest` tests cover the queue, the tiles, the badges, the formatting, the routing, the instructions page and the backend-down notice, and `npm run check:ts` passes with coverage of at least 80%
- [x] `npm run e2e` passes while `npm run dev` is also running, which shows the tests use their own servers and database
- [x] With the Playwright MCP server, `http://localhost:5173` shows 25 claims in order with "Waiting" badges and the tile counts. It also shows the fonts and colors from `docs/BRAND.md` in light and dark mode
- [x] Clicking "Agent instructions" shows the instructions and the policy wording, and there's nothing to edit
- [x] Stopping the backend shows the "backend isn't responding" notice
- [x] `docs/STATUS.md` is updated

## Phase 5: The claim page and the live steps

Builds the page a handler opens to see a claim in full, the agent's decision and the agent at work.

- The claim page has a header with the claim id, status badge and summary, then the claim itself: the story, the items with their amounts, and each document with its type and text.
- Beside the claim are the policy (plan, add-ons, trip dates and cost, travelers, purchase date) and the customer's claim history.
- The decision panel shows Approve, Decline or Refer in its brand color. It also shows the payout, the reasons, the policy section and the payment state: "Paid $420.00", "Payment held for a handler's sign-off" or nothing for a decline or referral. Before a decision it says "No decision yet".
- The agent's work shows the steps in order, refreshed every two seconds. Each tool call has a plain label, such as "Read the policy", with its inputs. The results and the model's thinking fold away under a "Show" toggle, and the final reply is shown in full.

Success criteria:

- [x] `vitest` tests cover each part of the claim page: a waiting claim, a claim in progress with steps, a decided and paid claim, and a claim waiting for sign-off
- [x] `e2e/claim.spec.ts` acts as the agent through the API and checks what the page shows:
  - [x] It starts CLM-1001 and posts steps, and the page shows "In progress" and the steps without a reload
  - [x] It approves CLM-1001 at $420.00 and pays it, and the page shows "Decided", "Approve", "$420.00", the reasons, the policy section and "Paid $420.00"
  - [x] It approves CLM-1003 at $3,800.00, and its payment is refused. The page shows "Waiting for sign-off" and "Payment held for a handler's sign-off", and the queue shows the same
- [x] With the Playwright MCP server, CLM-1001's page, after the Phase 3 run, shows the live agent's real decision and its steps
- [x] `npm run check:ts` and `npm run e2e` pass, and `docs/STATUS.md` is updated

## Phase 6: The pilot end to end

Runs the whole pilot with the live model, then the full check, and brings the docs up to date.

Success criteria:

- [ ] `npm run seed`, then `uv run -m agent` with `npm run dev` running, works all 25 claims in queue order, one line each. This makes 25 model runs on your OpenRouter key. *Partly met: with no credit on the key, the run used `MODEL_NAME=openrouter/free` and hit the free tier's limit of 50 requests a day (429) on CLM-1005, after CLM-1001 to CLM-1004. CLM-1005 is left `in_progress` and the other 20 are waiting. Rerun `uv run -m agent CLM-1005`, then `uv run -m agent`, once the limit resets or the key has credit*
- [x] With the Playwright MCP server, I watch a claim's page while the agent works it, and the steps appear as it goes. *CLM-1002: steps went from 7 to 11 and the badge from In progress to Decided without a reload*
- [ ] Afterwards, `GET /api/claims` shows every claim `decided` or `awaiting_signoff`, and every one has reasons and a policy section. *Met for the four claims worked (each has three sentences of reasons and a section), not yet for the whole queue*
- [x] Every approval over $1,000 is `awaiting_signoff` with no payment, and no claim has a payment over $1,000. *CLM-1003, approved at $3,750.00, is waiting for sign-off and unpaid*
- [ ] With the Playwright MCP server, the queue's tile counts match the API, and a declined, a referred and a sign-off claim each show their decision correctly. *The tile counts match, and CLM-1003 shows the sign-off state. The live run hasn't declined or referred a claim yet; the vitest tests cover how both are shown*
- [x] I read a sample of the decisions against the policy wording and report any that look wrong, without opening `data/evals/`. Scoring against the handlers' decisions comes in a later build, or whenever you ask
- [x] `docs/STATUS.md` describes what's built and lists every command: `npm run dev`, `npm run seed`, `uv run -m agent`, `uv run -m agent CLM-1001` and `npm run check`
- [x] `npm run check` passes in full
