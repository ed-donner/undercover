# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds the claims queue and enforces the rules, the UnderCover Agent that works claims through the backend's API, and a dashboard where the handlers watch the queue, read decisions and sign off large payouts.

The build goes in six phases. Each one leaves the product working and checked, so a problem shows up in the phase that caused it.

1. The backend's records: SQLite seeded from `data/`, read through the API
2. The backend's rules: decisions, payments, the $1,000 sign-off and the agent's instructions
3. The UnderCover Agent: tools on the API, recorded steps, and the command line
4. The dashboard: the queue and each claim in full
5. The dashboard: live steps, sign-off and the instructions
6. End to end: Playwright tests, a full run of the queue and the docs

## Key decisions

- **The backend enforces the rules, not the agent.** The agent can call `decide_claim` and `pay_claim` on any claim, and the backend refuses anything that breaks a rule: a payout above the amount claimed, a payout over $1,000 without a sign-off, an amount that differs from the approved payout, a second payment, or a sign-off by a handler who isn't allowed over the limit. The limit is "over $1,000", so $1,000.00 is paid straight away and $1,000.01 waits for sign-off. That's how the spec's rule "the system must block the payment until then, even if the agent tries to pay" holds no matter what the model does.
- **The agent sees only what it needs.** It gets the claim, the policy with its plan limits, the customer's claim history (not their contact details or date of birth) and the policy wording. The backend never reads `data/evals/`, so the agent can't reach the handlers' decisions, and a test checks this. The claims manual, `knowledge.json` and `policy_wording_short.md` stay out of the pilot, as the spec asks.
- **The agent's instructions live in the backend.** They're a Markdown file served by `get_agent_instructions`. The agent loads them through the API, as `docs/TECH_STACK.md` requires, and the dashboard shows the same text read-only.
- **Steps are recorded through the API.** The agent's runner streams the agent's updates and posts each tool call, tool result and reply to the backend as a step. The dashboard polls the claim every two seconds while it's in progress. Polling is simpler than websockets and fast enough for a person watching.
- **A failed run puts the claim back in the queue.** If the agent stops without a decision, or raises an error, the runner records a step saying what happened and calls `release_claim`, which moves the claim from `in_progress` back to `waiting` and keeps its steps. The command line reports the failure and moves on to the next claim. Both `uv run -m agent` and `uv run -m agent CLM-1001` then pick the claim up again, and nothing is ever stuck in progress.
- **SQLite with the standard library.** One `sqlite3` module, with nested data such as items and documents stored as JSON text. There's no ORM, because the pilot has few tables and simple queries. The database file is created and seeded from `data/` on first start, `uv run -m backend.seed` resets it, and the file is in `.gitignore`.
- **No optional inputs.** Every operation has fixed inputs, so a decline or a referral sends a payout of 0, for example. Decisions use a closed set: `approve`, `decline`, `refer`.
- **No new dashboard dependencies.** A small hash router (`#/`, `#/claims/CLM-1001`, `#/instructions`) and plain CSS with the brand's variables are enough for three screens.
- **End-to-end tests never touch your working data.** Playwright runs its own backend on port 8001 with a fresh database, and its own dashboard on port 5174, so `npm run e2e` doesn't overwrite the queue you're using with `npm run dev`.

## Claim states

| State | API value | Dashboard label | Color |
|---|---|---|---|
| Waiting | `waiting` | Waiting | Primary `#FF9933` |
| In progress | `in_progress` | In progress | Secondary `#06D6A0` |
| Waiting for sign-off | `awaiting_signoff` | Waiting for sign-off | Tertiary `#B8A1E3` |
| Decided | `decided` | Decided | Information `#118AB2` |

The seed data marks every claim `open`, which becomes `waiting`. A run that ends without a decision goes from `in_progress` back to `waiting`. A referral counts as decided, because it's a decision handed to a person. An approved payout over $1,000 waits for sign-off. When a handler signs off, the backend records the payment and the claim is decided.

## The API

All routes are under `/api`. Each one has an `operation_id` and a one-line docstring.

| Operation | Route | Used by |
|---|---|---|
| `health` | `GET /health` | dashboard |
| `list_claims` | `GET /claims` | dashboard, agent CLI |
| `get_claim` | `GET /claims/{claim_id}` | agent, dashboard |
| `get_policy` | `GET /policies/{policy_id}` | agent, dashboard |
| `get_claim_history` | `GET /customers/{customer_id}/history` | agent, dashboard |
| `get_policy_wording` | `GET /policy-wording` | agent |
| `get_agent_instructions` | `GET /agent/instructions` | agent, dashboard |
| `list_handlers` | `GET /handlers` | dashboard |
| `start_claim` | `POST /claims/{claim_id}/start` | agent runner |
| `add_step` | `POST /claims/{claim_id}/steps` | agent runner |
| `release_claim` | `POST /claims/{claim_id}/release` | agent runner |
| `decide_claim` | `POST /claims/{claim_id}/decision` | agent |
| `pay_claim` | `POST /claims/{claim_id}/payment` | agent |
| `sign_off_claim` | `POST /claims/{claim_id}/sign-off` | dashboard |

`get_claim` returns the claim with its customer's name, its state, its decision, its payment and its steps. The agent's tools wrap the operations it uses. `start_claim`, `add_step` and `release_claim` belong to the runner, and `sign_off_claim` is only for handlers, so the agent has no tool for either.

---

## Phase 1: The backend's records

Build the database and the read-only half of the API.

- `backend/db.py`: the schema (claims, policies, customers, plans, handlers, steps, payments), a connection to the file named in `UNDERCOVER_DB` (default `backend/undercover.db`), and seeding from an explicit list of files in `data/`
- `backend/seed.py`: `uv run -m backend.seed` rebuilds the database from `data/`
- `backend/main.py`: `list_claims` in queue order, `get_claim`, `get_policy` (the policy with its plan's limits and add-ons), `get_claim_history`, `get_policy_wording`, `list_handlers`, and 404s for unknown ids
- Tests against a temporary database

### Success criteria

- [x] `uv run pytest backend` passes, with tests for every route and for a 404
- [x] `uv run -m backend.seed` creates `backend/undercover.db` with 25 claims, 50 policies, 49 customers and 3 handlers
- [x] `GET /api/claims` returns 25 claims from CLM-1001 to CLM-1025, all `waiting`
- [x] `GET /api/policies/POL-2001` returns plan `premium` with `trip_delay_max` 800 and `deductible` 50
- [x] `GET /api/customers/CUS-3001/history` returns CLM-0412, with no email, phone, address or date of birth
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] A test confirms that seeding and the read routes open nothing under `data/evals/`, and that no response holds a field that only the evaluation files carry (as `data/README.md` lists them)
- [x] `npm run check:python` passes

## Phase 2: The backend's rules

Add the write operations and the rules that guard them.

- `start_claim`: moves a `waiting` claim to `in_progress`
- `release_claim`: moves an `in_progress` claim back to `waiting`, keeping its steps
- `add_step`: records a step (`kind` and `text`) with a timestamp
- `decide_claim`: takes `decision`, `payout`, `reasons` and `policy_section` for an `in_progress` claim. An approval needs a payout above 0 and no more than the amount claimed, and a decline or referral needs 0. An approval over the `payout_approval_limit` in `data/company.json` goes to `awaiting_signoff`, and any other decision goes to `decided`
- `pay_claim`: takes the `amount`. The backend refuses (409) unless the claim is approved, the amount equals the payout, nothing has been paid yet, and the payout is within the limit or a handler has signed off
- `sign_off_claim`: takes a `handler_id` for a claim in `awaiting_signoff`. The backend refuses (403) a handler whose `can_approve_over_limit` is false. A handler who can approve over the limit signs off, and the backend records the payment and moves the claim to `decided`. All three handlers in `data/` can approve over the limit, so the test adds one who can't to its own database
- `backend/agent_instructions.md` and `get_agent_instructions`. The instructions cover the order of work, deciding from the policy wording alone, working out the payout as section 10 sets out, referring when the claim needs judgment or information it lacks, explaining in two or three sentences with the section, and paying only after approving

### Success criteria

- [x] `uv run pytest backend` passes, with tests for each rule below
- [x] An approval of $420.00 makes the claim `decided`, and `pay_claim` with 420 records the payment
- [x] At the limit: an approval of $1,000.00 makes the claim `decided` and `pay_claim` with 1000 records the payment, while an approval of $1,000.01 makes it `awaiting_signoff` and `pay_claim` with 1000.01 returns 409
- [x] An approval of $1,250.00 makes the claim `awaiting_signoff`, and `pay_claim` with 1250 returns 409 with no payment recorded
- [x] After `sign_off_claim` with HND-01, that claim is `decided` and shows a payment of $1,250.00 signed off by Dana Whitfield
- [x] `sign_off_claim` by a handler who can't approve over the limit returns 403, and the claim stays `awaiting_signoff` with no payment
- [x] `sign_off_claim` with an unknown handler returns 404, and for a claim not in `awaiting_signoff` returns 409
- [x] `decide_claim` with a payout above the amount claimed returns 422, as an approval of $420.01 on CLM-1001 (claimed $420.00) does, and the claim stays `in_progress`
- [x] `release_claim` moves an `in_progress` claim back to `waiting` with its steps kept, and returns 409 for a claim in any other state
- [x] `pay_claim` returns 409 for a declined claim, a referred claim, a wrong amount and a second payment
- [x] `decide_claim` returns 409 for a claim that isn't `in_progress`, and 422 for an unknown decision
- [x] `GET /api/agent/instructions` returns the Markdown file
- [x] Every route in `/openapi.json` has an `operation_id`, a one-line description from its docstring, and only required parameters and body fields, which a test checks
- [x] `npm run check:python` passes

## Phase 3: The UnderCover Agent

Rebuild `agent/` around the claims API.

- `agent/main.py`: tools `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim` and `pay_claim`, each a thin call to the backend that returns the response, including a refusal, so the model sees it. `run(claim_id, thread_id)` fetches the instructions through the API, calls `start_claim`, streams the agent with `create_agent`, and posts each tool call, tool result and reply with `add_step`. If the agent finishes and the claim is still `in_progress`, or the agent raises an error, `run` records a step with the reason, calls `release_claim` and reports the failure to its caller
- `agent/__main__.py`: `uv run -m agent` works every `waiting` claim in queue order, and `uv run -m agent CLM-1001` works one claim. Each run gets a new thread id. The command prints each claim's outcome, prints a failed claim with its reason and keeps going, and ends with a summary and a non-zero exit code if any claim failed
- The model stays as it is: `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`
- Tests use a stub model with scripted tool calls against the real backend on a temporary database. They never call a model

### Success criteria

- [x] `uv run pytest agent` passes, with stub-model tests for:
  - [x] a claim approved under $1,000 and paid, with its steps recorded
  - [x] a claim approved over $1,000 whose payment the backend refuses, which stays in `awaiting_signoff`
  - [x] a decline, with no payment
  - [x] a stub model that replies without calling `decide_claim`: the claim goes back to `waiting` with a step saying the run stopped without a decision, the command line reports it and exits non-zero, and a second run of the same claim with a model that decides it succeeds
  - [x] a stub model that raises an error part way: the same, with the error in the step and in the command line's report, and the queue run going on to the next claim
  - [x] an error after the agent has decided: the decision stands, the error is recorded as a step, and the command line reports it without offering a rerun
  - [x] the command line working only `waiting` claims, in order
- [x] A test confirms the agent's tools are exactly the six above, with no sign-off tool
- [x] With `npm run dev:backend` running, `uv run -m agent CLM-1001` calls the real model, and CLM-1001 ends in a decision with a payout, two or three sentences of reasons, a policy section and its steps. This is one live call, costing well under a cent. Done: the agent approved $420.00 under Section 3, Trip Delay, with two sentences of reasons. OpenRouter then refused the next call for lack of credit, so the run stopped before `pay_claim`, which is what showed that an error after a decision needed its own handling
- [x] `npm run check:python` passes

## Phase 4: The dashboard, the queue and each claim

Build the read side of the dashboard to the brand.

- Fonts from Google Fonts and CSS variables for the brand colors and surfaces, with light and dark mode from the system setting
- A queue screen (`#/`): a count for each state, then a table of claims (id, customer, type, date submitted, amount claimed, state). A row opens the claim
- A claim screen (`#/claims/CLM-1001`): the story, items, documents, the policy and plan, the claim history, and the decision (decision, payout, reasons, policy section) with the payment, or a note that it isn't decided yet
- Typed API calls in one module, with no `any`
- Vitest tests with `fetch` stubbed

### Success criteria

- [x] `npx vitest run --root dashboard --coverage` passes with at least 80% coverage
- [x] In the browser, with the Playwright MCP server, `http://localhost:5173` shows the 25 claims with a count for each state
- [x] Opening CLM-1001 shows Maya Patel's story, three items totaling $420.00, the four documents and the Premium plan
- [x] After the Phase 3 run, CLM-1001 shows the agent's decision, payout, reasons and policy section
- [x] Money shows as $1,250.00 and ids in JetBrains Mono, and the page reads well in light and dark mode
- [x] `npm run check:ts` passes

## Phase 5: The dashboard, live steps, sign-off and instructions

Add what the team needs while the agent works.

- Steps on the claim screen, in order, labeled by kind. The claim screen polls every two seconds while the claim is `waiting` or `in_progress`, so it notices when the agent starts, and the queue screen polls while any claim is
- For a claim in `awaiting_signoff`: a notice that the payment waits for a handler, a handler picker from `list_handlers`, and a Sign off button that calls `sign_off_claim` and refreshes
- An instructions screen (`#/instructions`) showing the agent's instructions read-only, linked from the header

### Success criteria

- [x] Vitest tests cover the steps list, polling stopping once the claim leaves `in_progress`, sign-off and the instructions screen, with coverage still at least 80%
- [x] In the browser: while `uv run -m agent CLM-1002` runs, the claim screen shows steps appearing without a reload and the state moving from In progress to its outcome. Run with `MODEL_NAME=openrouter/free`, as the OpenRouter credit had run out: it approved $580.00 and paid it
- [x] For a claim made `awaiting_signoff` through the API, the dashboard shows the notice and, after signing off as Dana Whitfield, shows Decided and the payment
- [x] `#/instructions` shows the same text as `GET /api/agent/instructions`, with no way to edit it
- [x] `npm run check:ts` passes

## Phase 6: End to end

Prove the whole product works together and write it up.

- `playwright.config.ts`: the backend on port 8001 with its own database, reseeded at start, and the dashboard on port 5174 pointing at it. `vite.config.ts` reads the backend's address from an environment variable, defaulting to port 8000
- Playwright tests that drive the backend's API directly in place of the agent, so no model is called: the queue loads, a claim opens, steps and a decision appear, and an over-limit claim is signed off from the dashboard with its payment recorded
- Replace `e2e/health.spec.ts` with these tests
- A full run of the queue: `uv run -m backend.seed`, then `uv run -m agent`, with a short report of how many claims ended in each state. This makes about 25 live calls. A rough accuracy check against `data/evals/` waits until you ask, since the agent must never see it and `docs/PROCESS.md` keeps it closed
- `docs/STATUS.md`: what's built, how to run it (`npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed`, `npm run check`) and what's out of scope. A short README section if needed

### Success criteria

- [x] `npm run e2e` passes, and the database behind `npm run dev` is unchanged afterwards
- [ ] `uv run -m agent` works all 25 claims, and none is left `in_progress`. Any claim the agent failed on is back in `waiting`, is named in the summary, and runs again with `uv run -m agent <claim id>`. Not done: the OpenRouter credit ran out, and a run on `openrouter/free` hung on CLM-1004, then was cut short when the database was reseeded under it. These runs led to three fixes: a 120-second model timeout, Ctrl+C putting the claim back to waiting, and any run that ends without a decision counting as failed
- [ ] Every claim approved over $1,000 is `awaiting_signoff` with no payment, even where the agent tried to pay. Waits on the full run. On the partial run, CLM-1003 was approved at $3,750.00 and left waiting for sign-off, and the backend tests and e2e tests cover the rule
- [ ] In the browser, the queue shows the counts from the run (waits on the full run), and a decided claim shows its reasons and section
- [x] `docs/STATUS.md` lists every command, each one checked
- [x] `npm run check` passes in full

## Not in the pilot

As the spec sets out: the claims manual, sign-in, real payments and messages to customers. Also left for later days: scoring the agent against `data/evals/`, more agent tools and middleware, and durable state.
