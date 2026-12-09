# Pilot Plan: UnderCover Claims Platform

This plan implements the UnderCover claims pilot defined in [SPEC.md](SPEC.md) within the constraints of [TECH_STACK.md](TECH_STACK.md), [CODE_STANDARDS.md](CODE_STANDARDS.md), [BRAND.md](BRAND.md), and [PROCESS.md](PROCESS.md).

Scope boundaries for the pilot:
- The agent decides claims using the policy wording (`data/policy_wording.md`), customer policy records, and customer claim history. It does not use `data/claims_manual.md`, and it must never access `data/evals/` or `data/security/`.
- Every backend API operation has an `operation_id`, a one-line docstring, and no optional inputs.
- Payouts over `$1,000.00` require handler sign-off; the backend strictly blocks payment until signed off, even if the agent calls the pay endpoint.
- No sign-in, no real payments, and no customer messaging.

---

## Phase 1: SQLite Store, Seed Loader, and Read APIs

Build the SQLite persistence layer and read-only backend endpoints so the 25 queue claims, policies, customers, plans, handlers, policy wording, and agent instructions are served from the API.

### Work
- Add `backend/db.py` with SQLite schema initialization (using `UNDERCOVER_DB` env var with default `data/undercover.db` or local runtime path) for `claims`, `policies`, `customers`, `plans`, `handlers`, `settings`, `documents`, and `agent_steps`.
- Add `backend/seed.py` to idempotently seed an empty database from `data/company.json`, `data/plans.json`, `data/handlers.json`, `data/customers.json`, `data/policies.json`, `data/claims.json`, and `data/policy_wording.md` (explicitly excluding `data/evals/` and `data/security/`).
- Call database initialization and seeding on FastAPI startup in `backend/main.py` (via lifespan).
- Add Pydantic response models and read endpoints in `backend/main.py` (each with `operation_id`, one-line docstring, and no optional inputs):
  - `GET /api/health` (`health`)
  - `GET /api/claims` (`list_claims`) — returns all queue claims in queue order with status (`waiting`, `in_progress`, `waiting_for_sign_off`, `decided`), summary, `claim_type`, `amount_claimed`, `decision`, `payout`, `sign_off_required`, and `paid`
  - `GET /api/claims/{claim_id}` (`get_claim`) — returns full claim details, items, documents, linked policy, plan details, customer profile with `previous_claims`, decision fields, and `steps`
  - `GET /api/policies/{policy_id}` (`get_policy`) — returns the policy record and its plan limits/deductible/add-ons
  - `GET /api/customers/{customer_id}` (`get_customer`) — returns the customer record and claim history
  - `GET /api/policy-wording` (`get_policy_wording`) — returns `{ "version": ..., "content": ... }`
  - `GET /api/agent/instructions` (`get_agent_instructions`) — returns read-only `{ "instructions": ..., "model": ... }`
  - `GET /api/handlers` (`list_handlers`) — returns the three handlers from `handlers.json`
- Add pytest coverage in `backend/tests/` using temporary SQLite databases (`tmp_path`).

### Success Criteria
- [x] `uv run pytest backend/tests -q` passes with >= 80% coverage on `backend/`.
- [x] `uv run ruff format --check && uv run ruff check && npx pyright` passes with no errors on `backend/`.
- [x] Starting the backend seeds 25 claims (all initially `waiting`), 50 policies, customers, 3 plans, and 3 handlers, with zero rows from `data/evals/`.
- [x] `GET /api/claims` returns 200 with a JSON list of 25 claims in queue order (`CLM-1001` first).
- [x] `GET /api/claims/CLM-1001` returns 200 with claim items, documents, policy, plan, customer history, and an empty `steps` list.
- [x] `GET /api/claims/CLM-9999` returns 404.
- [x] `GET /api/agent/instructions` and `GET /api/policy-wording` return 200 with non-empty text.

---

## Phase 2: Claim Lifecycle, Step Logging, Sign-Off, and Payment Enforcement

Add the write APIs that record agent progress step by step, store claim decisions, enforce the `$1,000.00` sign-off gate on payment, and allow a handler to sign off.

### Work
- Define strict request/response schemas in `backend/schemas.py` (no optional inputs on FastAPI route handlers).
- Add write endpoints in `backend/main.py`:
  - `POST /api/claims/{claim_id}/start` (`start_claim`) — resets prior decision/steps for a fresh run and sets claim status to `in_progress`.
  - `POST /api/claims/{claim_id}/steps` (`record_step`) — appends a timestamped step (`step_type`, `summary`, `detail`) to `agent_steps`.
  - `POST /api/claims/{claim_id}/decide` (`decide_claim`) — saves `decision` (`approve`, `decline`, `refer`), `payout`, `rationale`, and `policy_section`; sets status to `waiting_for_sign_off` when `decision == "approve"` and `payout > 1000.00`, otherwise sets status to `decided`. Rejects negative payouts or non-zero payouts on `decline`/`refer` (`422`/`400`).
  - `POST /api/claims/{claim_id}/pay` (`pay_claim`) — separate operation taking `{ "amount": float }`. Blocks payment with `403` when `amount > 1000.00` (or approved payout `> 1000.00`) and handler sign-off has not occurred; blocks with `409` if claim is not approved, already paid, or `amount` does not match approved `payout`. Marks `paid = true` and records `paid_at`.
  - `POST /api/claims/{claim_id}/sign-off` (`sign_off_claim`) — takes `{ "handler_id": str }`, validates the handler exists, records `signed_off_by` and `signed_off_at`, transitions `waiting_for_sign_off` to `decided`, and marks payment authorized (allowing `pay_claim` to succeed or settling payment).
- Expand `backend/tests/` to cover every transition and failure mode.

### Success Criteria
- [x] `uv run pytest backend/tests -q` passes with >= 80% coverage, including tests for:
  - `start_claim` -> `record_step` -> `decide_claim` (`approve` <= `$1,000.00` -> `decided`) -> `pay_claim` (`200`, `paid=True`).
  - `decide_claim` (`approve` with `payout=1250.00`) -> status becomes `waiting_for_sign_off`.
  - `pay_claim` (`amount=1250.00`) before sign-off -> returns `403` and `paid` remains `False`.
  - `sign_off_claim` (`handler_id="HND-01"`) -> status becomes `decided`; subsequent `pay_claim` (`amount=1250.00`) -> returns `200` and `paid=True`.
  - `pay_claim` on a `decline` or `refer` claim -> returns `409`.
- [x] `npm run check:python` passes with all rules green.

---

## Phase 3: UnderCover Agent and CLI Queue Runner

Replace the hello-world tool in `agent/main.py` with the claims-handling agent using `langchain.agents.create_agent`, wired exclusively through the backend API, and add the CLI entry point `agent/__main__.py`.

### Work
- Keep `run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str` in `agent/main.py` so tests inject `StubModel` and `TestClient(app)`.
- Build agent tools that call the backend API via `backend()`:
  - `get_claim(claim_id: str)`
  - `get_policy(policy_id: str)`
  - `get_customer(customer_id: str)`
  - `get_policy_wording()`
  - `record_decision(claim_id: str, decision: Literal["approve", "decline", "refer"], payout: float, rationale: str, policy_section: str)`
  - `pay_claim(claim_id: str, amount: float)` — calls `POST /api/claims/{claim_id}/pay`; if backend returns `403` (over `$1,000.00` sign-off required), returns a clear message to the agent that the decision is saved and payment is blocked pending handler sign-off.
- Fetch system instructions from `GET /api/agent/instructions` and policy wording from `GET /api/policy-wording` before invoking the agent.
- Log step-by-step progress to `POST /api/claims/{claim_id}/steps` from `start_claim`, each tool invocation/result, and completion, so the dashboard shows live progress while the agent runs.
- Add `agent/__main__.py`:
  - `uv run -m agent` fetches `GET /api/claims`, processes every claim with `status == "waiting"` in queue order, and prints a concise summary per claim.
  - `uv run -m agent CLM-1001` processes the named claim with a unique `thread_id`.
- Update `agent/tests/test_agent.py` to test all tools, `StubModel` end-to-end claim processing, over-`$1,000.00` payment blocking, CLI single-claim mode, and CLI waiting-queue mode (no real LLM calls in tests).

### Success Criteria
- [x] `uv run pytest agent/tests -q` passes with >= 80% coverage on `agent/`, using `StubModel` and `TestClient(app)`.
- [x] `npm run check:python` passes cleanly (ruff format, ruff lint, pyright, pytest + coverage).
- [x] With `npm run dev` running and `OPENROUTER_API_KEY` (and optional `MODEL_NAME`) in `.env`, running `uv run -m agent CLM-1001` decides `CLM-1001`, logs steps in SQLite, and updates `GET /api/claims/CLM-1001` with `decision`, `payout`, `rationale`, `policy_section`, and non-empty `steps`.
- [x] `uv run -m agent` (`run_cli([])`) processes remaining `waiting` claims in queue order without touching `data/evals/` (verified in `test_cli_single_and_waiting_queue`).

---

## Phase 4: Claims Handler Dashboard UI

Build the React + TypeScript dashboard in `dashboard/` following [BRAND.md](BRAND.md) so handlers can monitor the queue, inspect claims, watch live step-by-step agent progress, sign off on payouts over `$1,000.00`, and view the read-only agent instructions.

### Work
- Update `dashboard/index.html` to load Google Fonts (`Instrument Sans`, `Instrument Serif`, `JetBrains Mono`) and set up `dashboard/src/index.css` with Brand light (`#F0F4F5` page, `#FFFFFF` rounded borderless panels, `#073B4C` ink) and dark (`#04232E` page, `#000000` panels, `#CDD8DB` ink) surfaces, plus Sea Green (`#06D6A0`), Marigold (`#FFC145`), Coral (`#F78C6B`), Cerulean (`#118AB2`), and Raspberry (`#EF476F`) accents.
- Create typed API client helpers in `dashboard/src/api.ts` (strict TypeScript, zero `any`).
- Build focused components in `dashboard/src/`:
  - **Queue sidebar / list**: shows all 25 claims with `claim_id`, `summary`, `claim_type`, formatted USD amounts (`$1,250.00`), and status badges (`waiting`, `in progress`, `waiting for sign-off`, `decided`), plus status filter pills and summary counts.
  - **Claim detail panel**: displays full story, claimed items, attached documents, policy & add-ons, customer profile & prior claim history, and the agent's decision card (decision, payout, rationale, policy section, payment state).
  - **Handler sign-off control**: visible when `status === "waiting_for_sign_off"`; lets a handler pick a handler from `/api/handlers` and click **Sign off and pay**, calling `sign-off` then `pay` and refreshing the claim.
  - **Live step-by-step agent activity panel**: renders `steps` in order and polls `/api/claims` / `/api/claims/{claim_id}` every 2 seconds while any claim is `in_progress` so handlers watch the agent work live.
  - **Agent instructions modal or tab**: read-only view populated from `GET /api/agent/instructions`.
- Add Vitest + React Testing Library tests in `dashboard/src/` covering queue rendering, filtering, claim selection, live step polling, sign-off and pay action, and read-only instructions view.

### Success Criteria
- [x] `npm run check:ts` passes (Prettier, ESLint with zero warnings/errors, `tsc`, and `vitest run --root dashboard --coverage` with >= 80% statement coverage).
- [x] In the browser (verified via Playwright headless Chromium against `http://localhost:5173`), the queue renders 25 claims with clear status badges, selecting a claim shows full details/policy/customer/documents, and the read-only instructions view displays the agent's prompt.
- [x] No console errors, no `any` types, US spelling, USD `$1,250.00` formatting, and no exclamation marks in UI copy.

---

## Phase 5: End-to-End Tests, Documentation, and Final Verification

Verify the full stack end-to-end with Playwright, update `docs/STATUS.md`, and run the complete verification suite.

### Work
- Expand `e2e/` Playwright tests (using an isolated or seeded backend state without calling an external LLM) to verify:
  - Dashboard loads and lists the claims queue.
  - Selecting a claim displays its story, policy, customer history, and documents.
  - Opening the read-only agent instructions view shows the instructions.
  - A claim in `waiting_for_sign_off` (payout > `$1,000.00`) blocks unpaid status until signed off, and clicking **Sign off and pay** transitions it to `decided` and `paid`.
- Update [STATUS.md](STATUS.md) with what is built and exact commands (`npm run dev`, `npm run check`, `uv run -m agent`, `uv run -m agent CLM-1001`).
- Visually inspect the live dashboard in light/dark views and desktop/mobile widths using the Playwright MCP server.

### Success Criteria
- [x] `npm run check` (`check:python`, `check:ts`, and `e2e`) exits 0 with >= 80% coverage in both Python and TypeScript.
- [x] Playwright browser check confirms queue, claim detail, step feed, sign-off flow, read-only instructions, dark mode, and mobile viewport render cleanly with Brand colors/fonts and zero localhost console/page errors.
- [x] `docs/STATUS.md` accurately documents the implemented pilot and all run commands.
- [x] `git status` shows no unintended files, no edits to `data/evals/`, and no `--no-verify` commits.
