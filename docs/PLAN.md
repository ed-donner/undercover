# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds UnderCover's records and enforces the rules, the UnderCover Agent that decides claims through the backend's API, and a dashboard where handlers watch the queue, read decisions and sign off large payouts.

## Approach

- **The backend is the source of truth and the rule keeper.** The agent and the dashboard both go through the same API. The $1,000 sign-off rule lives in the backend's pay operation, so it holds whatever the agent does.
- **SQLite with the standard library `sqlite3`.** A few tables, with each record's original JSON kept in a column. No ORM: the data is small and read mostly whole. The database file path comes from `UNDERCOVER_DB` (default `backend/undercover.db`, git-ignored), so tests and e2e runs use their own file.
- **Seeding reads named files only.** `backend/seed.py` loads `claims.json`, `policies.json`, `customers.json`, `plans.json`, `handlers.json`, `company.json` and `policy_wording.md`. It never touches `data/evals/`, `data/security/` or the claims manual, so the agent cannot reach them.
- **The agent's instructions live in the backend** (`backend/instructions.md`), served read-only by the API. The agent fetches them at the start of every run, and the dashboard shows the same text.
- **The agent records its own decision with a tool**, `record_decision`, rather than us parsing its final reply. Every step it takes (each model turn and tool call) is posted to the backend as it happens, which is how the dashboard shows progress live.
- **The dashboard polls** the backend every two seconds while a page is open. Simple, and enough for three handlers.

### Claim states

| State | Meaning |
|---|---|
| `waiting` | In the queue, not started (seeded from `open`) |
| `in_progress` | The agent is working on it |
| `awaiting_signoff` | Approved with a payout over $1,000; payment waits for a handler |
| `decided` | Approved and paid, declined, or referred |

### API

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | `operation_id` | Purpose |
|---|---|---|
| `GET /api/health` | `health` | Exists already |
| `GET /api/claims` | `list_claims` | The queue in order, with each claim's state |
| `GET /api/claims/{claim_id}` | `get_claim` | The claim in full, with its decision and payment |
| `GET /api/policies/{policy_id}` | `get_policy` | The policy with its plan's limits and add-ons |
| `GET /api/customers/{customer_id}` | `get_customer` | The customer and their claim history |
| `GET /api/policy-wording` | `get_policy_wording` | The policy wording as Markdown |
| `GET /api/instructions` | `get_instructions` | The agent's instructions |
| `GET /api/handlers` | `list_handlers` | The handlers, for sign-off |
| `POST /api/claims/{claim_id}/start` | `start_claim` | Move a waiting claim to `in_progress`, clearing old steps |
| `POST /api/claims/{claim_id}/steps` | `add_step` | Record one agent step (`kind`, `text`) |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | The agent's steps on the claim, in order |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | Record `decision`, `payout`, `reason`, `policy_section` |
| `POST /api/claims/{claim_id}/pay` | `pay_claim` | Pay an approved claim the given `amount` |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | A handler (`handler_id`) signs off and the payment is released |

Rules in the backend:

- `record_decision`: `decision` is `approve`, `decline` or `refer`. Decline and refer need a payout of 0. An approve over the company's `payout_approval_limit` moves the claim to `awaiting_signoff`; anything else to `decided`.
- `pay_claim`: refused with 409 unless the claim is approved, the amount equals the approved payout, it hasn't been paid, and the payout is within the limit or a handler has signed off. A successful payment leaves the claim `decided`.
- `sign_off_claim`: only on `awaiting_signoff`, by a known handler with `can_approve_over_limit`. It records who signed off and when, pays the approved payout, and moves the claim to `decided`.

## Phase 1: Backend records

Builds the database, the seed and the read operations, so everything after it has real data to work with.

- `backend/db.py`: connect to `UNDERCOVER_DB`, create tables.
- `backend/seed.py`: load the named files from `data/`; runnable as `uv run -m backend.seed` (drops and reseeds). The app seeds an empty database on startup.
- Read routes: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `list_handlers`, `get_instructions`.
- `backend/instructions.md`: a first version of the agent's instructions (role, steps to follow, payout method from section 10 of the wording, the $1,000 rule, answer format).

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for every read route and the seed
- [x] After `uv run -m backend.seed`, `GET /api/claims` returns 25 claims, all `waiting`, in queue order starting `CLM-1001`
- [x] `GET /api/claims/CLM-1001` returns the story, the three items totaling $420.00 and four documents
- [x] `GET /api/policies/POL-2001` returns plan `premium` with its limits (for example `trip_delay_max` 800.0)
- [x] `GET /api/customers/CUS-3001` returns one previous claim, `CLM-0412`
- [x] `GET /api/policy-wording` contains `## 10. How we work out your payment`
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] A test asserts the seed opens no path under `data/evals/` or `data/security/`, and no route returns text from them
- [x] `/openapi.json` shows an `operation_id` and a summary on every operation, and no optional parameters
- [x] `npm run check:python` passes

## Phase 2: Backend workflow and the payment rule

Builds the operations that change a claim, with the sign-off rule enforced in one place.

- Routes: `start_claim`, `add_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off_claim`, with the rules above.

Success criteria:

- [ ] `uv run pytest backend -q` passes, with tests for each rule below
- [ ] `start_claim` moves `waiting` to `in_progress`; steps added then come back in order from `list_steps`
- [ ] Approving with payout $420.00 leaves the claim `decided`; `pay_claim` with 420.00 succeeds and `get_claim` shows the payment
- [ ] Approving with payout $1,250.00 moves the claim to `awaiting_signoff`; `pay_claim` with 1250.00 returns 409 and no payment is recorded
- [ ] `sign_off_claim` with `HND-01` on that claim records the sign-off, records a $1,250.00 payment and moves it to `decided`
- [ ] `pay_claim` returns 409 for a declined claim, a referred claim, a wrong amount and a second payment
- [ ] `record_decision` returns 422 for an unknown decision, and for a decline or refer with a payout above 0
- [ ] `sign_off_claim` returns 409 on a claim that isn't `awaiting_signoff`, and 404 for an unknown handler
- [ ] `npm run check:python` passes with coverage of at least 80%

## Phase 3: The UnderCover Agent

Builds the agent on the skeleton's `run(claim_id, thread_id)`, reaching everything through the API.

- Tools, each a thin call to one backend operation: `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `record_decision`, `pay_claim`.
- `run` calls `start_claim`, fetches the instructions from `get_instructions`, then streams the agent and posts each model turn and tool call to `add_step`. An `InMemorySaver` checkpointer keys the conversation by `thread_id`.
- If the agent finishes without recording a decision, `run` records a refer with reason "The agent did not reach a decision." so no claim is left `in_progress`.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order; `uv run -m agent CLM-1001` works one claim. Each prints the claim id, decision and payout.
- Model as in the skeleton: `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`.

Success criteria:

- [ ] `uv run pytest agent -q` passes with a stub model, never a real one
- [ ] A stub-model test drives a full run on `CLM-1001` against a test backend: the claim ends `decided` with the stub's decision and payment, and `list_steps` shows each tool call
- [ ] A stub-model test approves a claim over $1,000 and calls `pay_claim`: the tool returns the backend's refusal, no payment is recorded and the claim is `awaiting_signoff`
- [ ] A stub-model test that ends with no decision leaves the claim `decided` as a refer
- [ ] A test asserts the agent's tools only call backend URLs, and no agent code references `data/`
- [ ] With the backend running and `OPENROUTER_API_KEY` set, `uv run -m agent CLM-1001` prints a decision with a payout and reason, and `GET /api/claims/CLM-1001` shows it with a policy section
- [ ] `npm run check:python` passes

## Phase 4: Dashboard queue and instructions

Builds the dashboard's frame and the two simpler pages, in the brand.

- Brand: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts; the brand colors and surfaces as CSS variables, light and dark mode from the system setting; rounded panels with no outline.
- Navigation between Queue and Instructions, with `react-router`.
- Queue page: a table of claims (id in JetBrains Mono, customer, type, amount claimed as $1,250.00, submitted date) with a state badge: Waiting (Sea Green), In progress (Marigold), Waiting for sign-off (Coral), Decided (Cerulean), with darkened text where needed for contrast. Counts per state at the top. Polls every two seconds. Each row links to the claim.
- Instructions page: the agent's instructions from `get_instructions`, read only.
- A small typed API module shared by the pages.

Success criteria:

- [ ] `vitest` tests for the queue (renders claims, badges, money format) and the instructions page pass with a mocked `fetch`
- [ ] With `npm run dev` running, Playwright MCP at `http://localhost:5173` shows 25 claims in queue order with state badges and counts
- [ ] After `uv run -m agent CLM-1001` (or a decision posted with `curl`), the queue shows CLM-1001 as Decided within a few seconds without a reload
- [ ] The Instructions page shows the same text as `GET /api/instructions` and has no way to edit it
- [ ] Screenshots in light and dark mode match `docs/BRAND.md`: the fonts, the colors, no one-edge borders, no top-of-page lines
- [ ] `npm run check:ts` passes with strict TypeScript, no `any`, and coverage of at least 80%

## Phase 5: Dashboard claim page

Builds the page a handler uses to read a claim and act on it.

- The claim in full: story, items, documents, the policy and plan, and the customer's claim history.
- The decision panel: decision, payout, the two or three sentence reason and the policy section; the payment and who signed off, when there is one.
- For a claim waiting for sign-off: a handler picker (from `list_handlers`) and a Sign off button that calls `sign_off_claim`.
- The agent's steps, in order, polled every two seconds while the claim is in progress.

Success criteria:

- [ ] `vitest` tests for the claim page cover a waiting claim, a decided claim, a claim waiting for sign-off and the sign-off action
- [ ] In the browser, `/claims/CLM-1001` shows the story, items, documents, policy and history
- [ ] While `uv run -m agent CLM-1002` runs, its claim page shows steps appearing one by one, then the decision
- [ ] A claim set to approve over $1,000 shows Waiting for sign-off and no payment; signing off as Dana Whitfield shows the payment and moves it to Decided on the page and in the queue
- [ ] `npm run check:ts` passes

## Phase 6: End-to-end tests and handover

Locks the whole flow in with Playwright tests and brings the docs up to date.

- E2E runs against its own database (`UNDERCOVER_DB` set in `playwright.config.ts`, reseeded at start). Tests post decisions through the API in place of a model, so they never call one.
- Tests: the queue shows 25 waiting claims; a claim page shows the claim; the instructions page shows the instructions; a decided claim shows its decision and reason; an over-limit approval waits for sign-off, cannot be paid, and is paid after sign-off.
- `docs/STATUS.md`: what's built and every command (`npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check`). A short note in the README if needed.

Success criteria:

- [ ] `npm run e2e` passes, and the old health test is updated or replaced
- [ ] `npm run check` passes in full
- [ ] `uv run -m backend.seed` then `uv run -m agent` works every claim: none is left `waiting` or `in_progress`, and the dashboard shows each decision with a reason and policy section
- [ ] Every claim with an approved payout over $1,000 is `awaiting_signoff` with no payment
- [ ] `docs/STATUS.md` lists what is built and how to run it
