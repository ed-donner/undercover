# Pilot Plan

This plan covers the UnderCover claims pilot defined in `docs/SPEC.md`, following `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md`, and `docs/BRAND.md`.

The pilot builds:
- A FastAPI + SQLite backend seeded from `data/` (excluding `data/evals/` and `data/claims_manual.md`), enforcing the $1,000 payout sign-off rule in the backend.
- The UnderCover Agent using LangChain `create_agent` on OpenRouter, accessing claims, policies, customers, policy wording, and its own instructions strictly through the backend API, runnable via `uv run -m agent` and `uv run -m agent <CLAIM_ID>`.
- A branded React + Vite + TypeScript dashboard showing the claims queue, full claim details with decisions and reasons, live step-by-step agent activity, handler sign-off for payouts over $1,000, and read-only agent instructions.
- Automated unit, integration, and Playwright end-to-end tests passing `npm run check`.

Out of scope for the pilot: the claims manual, user sign-in, real payments, and customer notifications.

---

## Phase 1: SQLite database, seed loader, and read-only backend API

**What this phase builds:**
- A SQLite persistence layer (`backend/db.py`) whose path defaults to `data/undercover.db` and can be overridden via `UNDERCOVER_DB_PATH` for isolated tests.
- An idempotent seed loader that populates SQLite on startup from `data/company.json`, `data/plans.json`, `data/policies.json`, `data/customers.json`, `data/handlers.json`, `data/claims.json`, and `data/policy_wording.md`. It never reads `data/evals/` or `data/claims_manual.md`.
- Seeded claims start with status `waiting`. The agent's system instructions are stored in SQLite (seeded from a default pilot prompt) so the agent and dashboard share one source of truth.
- Read-only FastAPI endpoints in `backend/main.py`, each with an explicit `operation_id`, a one-line docstring, and no optional inputs:
  - `GET /api/health` (`health`)
  - `GET /api/claims` (`list_claims`) — returns all 25 claims in queue order with summary fields, status, amount claimed, and decision/payout if present.
  - `GET /api/claims/{claim_id}` (`get_claim`) — returns the full claim (story, items, documents, status, decision, payout, reason, policy section, payment and sign-off fields, and activity steps).
  - `GET /api/policies/{policy_id}` (`get_policy`) — returns the policy with its plan limits and add-on details attached.
  - `GET /api/customers/{customer_id}` (`get_customer`) — returns the customer record and `previous_claims` history.
  - `GET /api/policy-wording` (`get_policy_wording`) — returns `policy_wording.md` content and version.
  - `GET /api/instructions` (`get_instructions`) — returns the read-only agent instructions.
  - `GET /api/handlers` (`list_handlers`) — returns the claims handlers.

**Why this approach:**
Putting all business data, policy wording, and instructions behind FastAPI + SQLite guarantees that the agent only interacts through the backend API (never reading `data/` directly), keeps state durable across restarts, and allows fast isolated testing with a temporary database file.

**Success criteria:**
- [x] `uv run pytest -q backend` passes tests covering idempotent seeding (25 claims, 3 handlers, plans, policies, customers, policy wording, instructions), all read-only endpoints, and 404 responses for unknown IDs, with >= 80% coverage on `backend/`.
- [x] Every route in `backend/main.py` has an `operation_id`, a one-line docstring, and no optional parameters (verified by a unit test inspecting `app.openapi()`).
- [x] Starting the backend (`uv run -m uvicorn backend.main:app --port 8000`) and calling `GET /api/claims` returns 25 claims with `status: "waiting"` and `CLM-1001` first.
- [x] Calling `GET /api/claims/CLM-1001`, `GET /api/policies/POL-2001`, `GET /api/customers/CUS-3001`, `GET /api/policy-wording`, `GET /api/instructions`, and `GET /api/handlers` each return HTTP 200 with the expected JSON payload.
- [x] `npm run check:python` passes with zero errors.

---

## Phase 2: Claim lifecycle, step logging, payment guard, and handler sign-off API

**What this phase builds:**
- Write endpoints in `backend/main.py` (each with `operation_id`, one-line docstring, and no optional inputs):
  - `POST /api/claims/{claim_id}/start` (`start_claim`) — transitions a claim to `in_progress` and logs a starting step.
  - `POST /api/claims/{claim_id}/steps` (`add_claim_step`) — appends a timestamped step (`kind`, `detail`) to the claim's activity log so the dashboard can show live progress.
  - `POST /api/claims/{claim_id}/decision` (`record_decision`) — accepts `decision` (`approve`, `decline`, or `refer`), `payout`, `reason`, and `policy_section`. Validates that `payout` is `0.0` for `decline`/`refer` and `>= 0.0` for `approve`. Sets status to `waiting_for_sign_off` when `decision == "approve"` and `payout > payout_approval_limit` ($1,000 from `company.json`), and `decided` otherwise.
  - `POST /api/claims/{claim_id}/pay` (`pay_claim`) — separate operation taking `{ "amount": float }`. Enforces the hard payment guard: returns HTTP 403 if the claim is not approved, if `amount` does not match the approved payout or is `<= 0`, or if `amount > payout_approval_limit` and the claim has not been signed off by a handler. On success, records `paid_amount` and `paid_at` and sets status to `decided`.
  - `POST /api/claims/{claim_id}/sign-off` (`sign_off_claim`) — accepts `{ "handler_id": str }` (validated against seeded handlers), records `signed_off_by` and `signed_off_at` on a `waiting_for_sign_off` claim, and completes payment (`paid_amount`, `paid_at`, status `decided`).

**Why this approach:**
Enforcing the $1,000 approval limit inside the backend's dedicated `pay_claim` endpoint guarantees that payment is blocked by the system even if the agent ignores its instructions and attempts to pay. Keeping `record_decision` and `pay_claim` separate directly follows `docs/TECH_STACK.md`.

**Success criteria:**
- [ ] `uv run pytest -q backend` passes tests covering:
  - `start_claim` transitions status to `in_progress` and records a step.
  - `add_claim_step` appends ordered steps returned by `GET /api/claims/{claim_id}`.
  - `record_decision` for an approved payout <= $1,000 sets `decided`, and `pay_claim` succeeds with HTTP 200 and records `paid_amount`.
  - `record_decision` for an approved payout > $1,000 sets `waiting_for_sign_off`, and `pay_claim` returns HTTP 403 with `paid_amount` still unset.
  - `sign_off_claim` with a valid `handler_id` records sign-off, pays the claim, and sets status to `decided`; invalid `handler_id` returns HTTP 404.
  - `record_decision` for `decline` and `refer` sets `decided` and blocks `pay_claim` with HTTP 403.
- [ ] API smoke check against the running backend confirms `POST /api/claims/CLM-1001/decision` with payout `1500.0` sets `waiting_for_sign_off` and `POST /api/claims/CLM-1001/pay` with `{"amount": 1500.0}` returns HTTP 403.
- [ ] `npm run check:python` passes with >= 80% coverage.

---

## Phase 3: The UnderCover Agent and CLI runner

**What this phase builds:**
- Updates `agent/main.py` while keeping the `run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str` entry point and `openai/gpt-6-luna` (low reasoning effort) / `MODEL_NAME` configuration.
- Fetches the system prompt from `GET /api/instructions` before invoking `create_agent`.
- Replaces the skeleton health tool with backend-backed LangChain tools:
  - `get_claim(claim_id: str)`
  - `get_policy(policy_id: str)`
  - `get_customer(customer_id: str)`
  - `get_policy_wording()`
  - `record_decision(claim_id: str, decision: str, payout: float, reason: str, policy_section: str)`
  - `pay_claim(claim_id: str, amount: float)`
- Calls `POST /api/claims/{claim_id}/start` at the start of `run` and posts a concise activity step to `POST /api/claims/{claim_id}/steps` as each tool runs and when the agent finishes, so the dashboard shows live step-by-step progress.
- Adds `agent/__main__.py` so the CLI works as specified:
  - `uv run -m agent CLM-1001` processes one claim.
  - `uv run -m agent` fetches `GET /api/claims` and processes every `waiting` claim in queue order.
- Unit tests in `agent/tests/test_agent.py` using `StubModel` and FastAPI `TestClient` (no live LLM calls).

**Why this approach:**
Routing every read, write, and instruction fetch through the backend API ensures strict separation between the agent and `data/` (protecting `data/evals/`), while logging steps from the tool wrappers makes agent progress observable in real time without complicating the model's job.

**Success criteria:**
- [ ] `uv run pytest -q agent` passes tests using `StubModel` covering:
  - Reading instructions, claim, policy, customer history, and policy wording via the backend API.
  - Approving and paying a claim <= $1,000 (ends `decided` and paid, with steps recorded).
  - Approving a claim > $1,000 where an attempted `pay_claim` is cleanly reported as blocked by the backend (ends `waiting_for_sign_off`, unpaid).
  - Declining and referring a claim (ends `decided`, unpaid).
  - CLI runner handling both single-claim (`CLM-1001`) and queue (`waiting` claims in order) modes.
- [ ] `uv run -m agent --help` (or invalid claim ID handling) exits cleanly with clear output.
- [ ] `npm run check:python` passes with >= 80% coverage across `backend/` and `agent/`.

---

## Phase 4: Branded dashboard — Claims queue and read-only instructions

**What this phase builds:**
- Loads `Instrument Sans`, `Instrument Serif`, and `JetBrains Mono` from Google Fonts in `dashboard/index.html` and sets up brand CSS tokens in `dashboard/src/styles.css` following `docs/BRAND.md`:
  - Light mode (`#F0F4F5` page background, white rounded panels without outlines, Midnight `#073B4C` ink) and dark mode (`#04232E` page background, black panels, Sea Mist `#CDD8DB` ink).
  - Status and accent colors: Sea Green `#06D6A0`, Marigold `#FFC145`, Coral `#F78C6B`, Cerulean `#118AB2`, Raspberry `#EF476F` (darkened for small text on light backgrounds, lightened on dark).
  - No single-edge borders on panels, no thin top lines, no heavy gradients, US dollar formatting (`$1,250.00`), plain business English with no exclamation marks.
- Top-level navigation switching between **Claims queue** and **Agent instructions**.
- **Claims queue** view (`GET /api/claims`):
  - Summary counters for `Waiting`, `In progress`, `Waiting for sign-off`, and `Decided`.
  - Status filter pills and a queue list displaying claim ID (`JetBrains Mono`), summary, customer name, claim type, amount claimed, status badge, and decision/payout when decided.
  - Periodic refresh while on the queue so status transitions appear automatically as the agent runs.
- **Agent instructions** view (`GET /api/instructions`):
  - Read-only presentation of the agent's current instructions with no edit controls.
- Vitest unit tests in `dashboard/src/` covering queue rendering, status filtering, USD formatting, navigation, and read-only instructions display.

**Why this approach:**
Building the brand system, navigation, queue overview, and read-only instructions first establishes clean component boundaries and styling rules before adding the richer claim detail and sign-off interactions.

**Success criteria:**
- [ ] `npm run check:ts` passes (Prettier, ESLint, `tsc`, and Vitest with >= 80% statement coverage).
- [ ] With `npm run dev` running, inspecting `http://localhost:5173` in the browser via the Playwright MCP server confirms:
  - The queue renders all 25 claims with `CLM-1001`, status counts, and formatted USD amounts.
  - Switching to **Agent instructions** displays the read-only prompt from `GET /api/instructions` with no editable inputs.
  - Visual layout matches `docs/BRAND.md` (fonts loaded, `#F0F4F5` surface, rounded outline-free white cards, no single-edge borders or top hairlines).

---

## Phase 5: Claim detail view, step-by-step activity log, and handler sign-off

**What this phase builds:**
- Selecting any claim from the queue opens the **Claim detail** view, fetching `GET /api/claims/{claim_id}`, `GET /api/policies/{policy_id}`, `GET /api/customers/{customer_id}`, and `GET /api/handlers`:
  - Full claim panel: customer story, incident date and location, itemized amounts claimed, total claimed in USD, and all supporting documents.
  - Policy and customer context panel: plan name, add-ons, trip dates and destination, trip cost, travelers, and customer's previous claims history.
  - **Decision** panel: displays decision (`Approved`, `Declined`, `Referred`), approved payout in USD, 2–3 sentence explanation, cited policy section, and payment status (`Paid`, `Waiting for sign-off`, or `Not paid`).
  - **Handler sign-off** panel (shown when status is `waiting_for_sign_off`): lets a handler choose their name from the handlers list and click **Sign off and pay**, calling `POST /api/claims/{claim_id}/sign-off` and immediately updating the claim to `Decided` and `Paid` with the handler's name.
  - **Agent activity** panel: displays the ordered, timestamped step-by-step log of what the agent did (or is doing) on the claim, polling every few seconds while status is `in_progress` so handlers can watch steps live.
- Vitest unit tests covering claim detail rendering, policy/customer history display, live step list, and handler sign-off submission and state update.

**Why this approach:**
Separating the detail view and sign-off workflow into its own phase keeps each PR/commit focused and lets us verify every claim state (`waiting`, `in_progress`, `waiting_for_sign_off`, `decided`) thoroughly in both unit tests and the browser.

**Success criteria:**
- [ ] `npm run check:ts` passes with >= 80% statement coverage.
- [ ] With `npm run dev` running, inspecting the Claim Detail view in the browser via the Playwright MCP server confirms:
  - Clicking `CLM-1001` displays the full story, 3 claimed items, 4 supporting documents, policy details (`UnderCover Premium`, Rome trip), and Maya Patel's prior claim history.
  - Activity steps posted via `POST /api/claims/{claim_id}/steps` appear in order in the Agent Activity panel.
  - A claim in `waiting_for_sign_off` shows the handler selector and **Sign off and pay** button; clicking it updates the claim to `Decided` and `Paid` and shows the signing handler's name.

---

## Phase 6: End-to-end tests, documentation, and full verification

**What this phase builds:**
- Playwright end-to-end tests in `e2e/` replacing the hello-world skeleton test with coverage of the pilot workflows:
  - Dashboard loads the queue with 25 claims and status counts.
  - Opening a claim shows full claim details, policy details, and customer history.
  - Viewing the Agent Instructions screen shows read-only instructions.
  - End-to-end sign-off flow: an API-driven over-$1,000 approval enters `waiting_for_sign_off`, an attempted `pay` is blocked with 403, the dashboard shows the claim waiting for sign-off with its activity steps and decision reason, and signing off in the UI transitions the claim to `Decided` and `Paid` (with test cleanup/reset so repeated `npm run e2e` runs stay deterministic).
- Updates `docs/STATUS.md` with what is built and all commands (`npm run dev`, `npm run check`, `uv run -m agent`, `uv run -m agent CLM-1001`).
- Runs `npm run check` across Python, TypeScript, and Playwright, and performs a final visual verification in the browser via the Playwright MCP server.

**Why this approach:**
Running full-stack Playwright tests against the real FastAPI + SQLite backend and Vite dashboard verifies every contract end-to-end and ensures the pilot is ready for both automated checks and manual demos.

**Success criteria:**
- [ ] `npm run check` passes completely (`check:python`, `check:ts`, and `e2e`) with zero errors and >= 80% coverage on both Python and TypeScript.
- [ ] `docs/STATUS.md` accurately lists all implemented components and exact commands (`npm run dev`, `npm run check`, `uv run -m agent`, `uv run -m agent CLM-1001`).
- [ ] Visual check in the browser via the Playwright MCP server confirms the queue, claim detail, activity steps, sign-off flow, and read-only instructions render cleanly with no console errors.
