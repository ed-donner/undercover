# Pilot Plan

This plan delivers the UnderCover Travel Insurance claims pilot described in `docs/SPEC.md`, following `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md`, and `docs/BRAND.md`.

## Architecture Overview

- **`backend/` (FastAPI + SQLite)**: Single source of truth for claims, policies, customers, plans, handlers, policy wording, read-only agent instructions, step-by-step agent progress logs, decisions, sign-offs, and payments. Seeds automatically from `data/` (never reading `data/evals/` or `data/claims_manual.md`). Every endpoint defines an `operation_id`, a one-line docstring, and no optional inputs.
- **`agent/` (LangChain `create_agent` on OpenRouter)**: Reaches all data and its own instructions exclusively through the backend API. Logs each step to the backend as it works so the dashboard can display live progress. Exposes `run(claim_id, thread_id)` and a CLI (`uv run -m agent` for all waiting claims in queue order; `uv run -m agent CLM-1001` for one claim).
- **`dashboard/` (React + Vite + TypeScript)**: Implements the monochrome, editorial design system in `docs/BRAND.md` (Inter, Newsreader, JetBrains Mono; light and dark modes; OpenAI chart/status accents reserved for claim states and alerts). Displays the queue, full claim detail with live agent steps and handler sign-off, and read-only agent instructions.
- **`e2e/` (Playwright)**: Verifies the complete user and handler flows against the running backend and dashboard.

---

## Phase 1: Backend database, seed data, and read APIs

### What it builds
- `backend/db.py`: SQLite schema initialization and idempotent seeding from `data/company.json`, `data/plans.json`, `data/policies.json`, `data/customers.json`, `data/handlers.json`, `data/claims.json`, and `data/policy_wording.md` (strictly excluding `data/evals/` and `data/claims_manual.md`). Stores the default read-only agent instructions in SQLite. Supports overriding the database path via environment variable (e.g. `UNDERCOVER_DB_PATH`) so tests use an isolated temporary database.
- `backend/models.py`: Pydantic response models for claims, policies, plans, customers, handlers, policy wording, instructions, and agent steps.
- `backend/main.py`: FastAPI lifespan hook to initialize/seed SQLite and read-only endpoints, each with an `operation_id`, a one-line docstring, and no optional inputs:
  - `GET /api/health` (`health`)
  - `GET /api/claims` (`list_claims`)
  - `GET /api/claims/{claim_id}` (`get_claim`)
  - `GET /api/policies/{policy_id}` (`get_policy`)
  - `GET /api/customers/{customer_id}` (`get_customer`)
  - `GET /api/policy-wording` (`get_policy_wording`)
  - `GET /api/instructions` (`get_instructions`)
  - `GET /api/handlers` (`list_handlers`)
- `backend/tests/test_read_api.py`: Unit tests covering database seeding idempotency, all read endpoints, 404 responses for unknown IDs, and verification that `data/evals/` is never loaded.

### Why this approach
- Using Python's built-in `sqlite3` with Pydantic models keeps the backend simple and dependency-light per `docs/CODE_STANDARDS.md`, while giving durable local state that restarts cleanly.
- Keeping every endpoint free of optional inputs satisfies `docs/TECH_STACK.md` and keeps tool schemas unambiguous for both the agent and future gateways.
- Serving agent instructions from `GET /api/instructions` ensures the agent and dashboard always reflect the exact same read-only instructions.

### Success criteria
- [x] `uv run pytest backend/` passes with >= 80% coverage across `backend/`.
- [x] `uv run ruff format --check && uv run ruff check && pyright` pass with zero errors.
- [x] `GET /api/claims` returns all 25 seeded claims in queue order (`CLM-1001` first), each with status `waiting`.
- [x] `GET /api/claims/CLM-1001` returns the full claim story, items, documents, linked policy/plan, customer history, and an empty `steps` list.
- [x] `GET /api/policies/POL-2001`, `GET /api/customers/CUS-3001`, `GET /api/policy-wording`, `GET /api/instructions`, and `GET /api/handlers` return `200 OK` with the expected seeded payloads.
- [x] Every FastAPI route in `app.openapi()` has an `operation_id`, a one-line docstring, and no optional parameters.
- [x] Seeding twice produces the same 25 claims with no duplicates, and no route or table references `data/evals/` or `claims_manual.md`.

---

## Phase 2: Backend workflow, payment guardrail, and sign-off APIs

### What it builds
- Request/response models and write endpoints in `backend/main.py` (all with `operation_id`, one-line docstrings, and no optional inputs):
  - `POST /api/claims/{claim_id}/start` (`start_claim`): transitions a claim to `in_progress`, resets any prior run steps, and logs a start event.
  - `POST /api/claims/{claim_id}/steps` (`add_claim_step`): takes `step_type` and `message` and appends a timestamped step to `claim_events` so the dashboard can show live progress.
  - `POST /api/claims/{claim_id}/decision` (`record_decision`): takes `decision` (`approve`, `decline`, or `refer`), `payout`, `reason`, and `policy_section`. For `approve` with `payout > 1000` (from `company.json`), sets status to `waiting_for_sign_off`; for `approve` with `payout <= 1000`, `decline`, or `refer`, sets status to `decided`.
  - `POST /api/claims/{claim_id}/pay` (`pay_claim`): separate operation taking `amount`. Enforces the $1,000 approval limit in the backend: if `amount > 1000` (or the approved payout > 1000) and the claim has not been signed off by a handler, returns `403 Forbidden` and leaves `paid = false`. When allowed, records `paid = true` and `paid_amount = amount`.
  - `POST /api/claims/{claim_id}/sign-off` (`sign_off_claim`): takes `handler_id`, validates the handler exists and can approve over-limit payouts, records `signed_off_by` and `signed_off_at`, completes payment of the approved payout, logs a sign-off step, and transitions the claim to `decided`.
- `backend/tests/test_workflow_api.py`: Tests covering the full claim lifecycle (`waiting` -> `in_progress` -> `decided` and `waiting_for_sign_off` -> `decided`), step logging, direct payment <= $1,000, blocked payment > $1,000 before sign-off (even if `pay_claim` is called directly), and successful sign-off + payment by a valid handler.

### Why this approach
- Enforcing the $1,000 payout block inside `pay_claim` guarantees the business rule at the system boundary regardless of what the LLM attempts to do.
- Separating `record_decision` from `pay_claim` matches `docs/TECH_STACK.md` ("Paying a claim is a separate operation that takes the amount") and makes the approval-vs-payment boundary explicit in both the API and the audit trail.

### Success criteria
- [x] `uv run pytest backend/` passes with >= 80% coverage across `backend/`.
- [x] `uv run ruff format --check && uv run ruff check && pyright` pass with zero errors.
- [x] Calling `POST /api/claims/CLM-1001/start`, `POST /api/claims/CLM-1001/steps`, `POST /api/claims/CLM-1001/decision` (`approve`, `420.0`), and `POST /api/claims/CLM-1001/pay` (`420.0`) results in `status: "decided"`, `paid: true`, `paid_amount: 420.0`, and persisted steps in `GET /api/claims/CLM-1001`.
- [x] Calling `POST /api/claims/CLM-1002/decision` (`approve`, `1500.0`) sets `status: "waiting_for_sign_off"` and `paid: false`.
- [x] Calling `POST /api/claims/CLM-1002/pay` (`1500.0`) before sign-off returns `403` and leaves `paid: false`.
- [x] Calling `POST /api/claims/CLM-1002/sign-off` (`handler_id: "HND-01"`) succeeds, sets `signed_off_by: "HND-01"`, `paid: true`, `paid_amount: 1500.0`, and `status: "decided"`.

---

## Phase 3: UnderCover Agent tools, runner, and CLI

### What it builds
- `agent/main.py`: Replaces the hello-world stub with the full UnderCover Agent using LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` with `low` reasoning effort by default, or `MODEL_NAME` if set):
  - Fetches its system instructions from `GET /api/instructions` before each run (never reading `data/` directly).
  - Marks the claim `in_progress` via `POST /api/claims/{claim_id}/start`.
  - Provides backend-backed tools that each log a clear progress step via `POST /api/claims/{claim_id}/steps`:
    - `get_claim(claim_id)`
    - `get_policy(policy_id)`
    - `get_customer(customer_id)`
    - `get_policy_wording()`
    - `record_decision(claim_id, decision, payout, reason, policy_section)`
    - `pay_claim(claim_id, amount)` (handles the `403` over-limit response gracefully by logging that payment is waiting for handler sign-off).
  - Keeps the single entry point `run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str`.
- `agent/__main__.py`: CLI entry point:
  - `uv run -m agent` fetches `GET /api/claims` and runs `run(claim_id, thread_id)` for every claim with status `waiting` in queue order, printing a concise status line for each.
  - `uv run -m agent CLM-1001` runs the agent on that single claim.
- `agent/tests/test_agent.py`: Unit tests using a stub `GenericFakeChatModel` and FastAPI `TestClient` (no real LLM calls) covering:
  - Approve + pay <= $1,000 end-to-end through the agent tools
  - Approve > $1,000 where payment is blocked and status stays `waiting_for_sign_off`
  - Decline / refer flow
  - CLI single-claim mode and waiting-queue mode
  - Verification that the agent never reads `data/` directly and fetches instructions via `GET /api/instructions`.

### Why this approach
- Routing every tool call through the backend API satisfies `docs/TECH_STACK.md` and automatically feeds the step-by-step progress log so handlers can watch the agent work in real time.
- Injecting `llm: BaseChatModel | None = None` keeps unit tests fast, deterministic, and completely free of live model calls per `docs/PROCESS.md`.

### Success criteria
- [x] `uv run pytest agent/` passes with >= 80% coverage across `agent/` using only a stub model.
- [x] `uv run ruff format --check && uv run ruff check && pyright` pass with zero errors.
- [x] `uv run -m agent --help` (or invalid usage check) and mocked CLI tests confirm both `uv run -m agent` (queue order) and `uv run -m agent CLM-1001` (single claim) work cleanly.
- [x] Stub-model test confirms an approved claim <= $1,000 is decided and paid, an approved claim > $1,000 stays `waiting_for_sign_off` with `paid: false`, and step logs are recorded in SQLite.

---

## Phase 4: Dashboard foundation, design system, and claims queue

### What it builds
- `dashboard/index.html`: Loads Google Fonts (`Inter`, `Newsreader`, `JetBrains Mono`) per `docs/BRAND.md`.
- `dashboard/src/styles.css`: Implements the `docs/BRAND.md` OpenAI-inspired design system using CSS custom properties for light mode (`#FFFFFF` page, `#F5F5F5` cards, `#000000` ink, `#5D5D5D` muted) and dark mode (`#000000` page, `#181818` cards, `#FFFFFF` ink, `#AFAFAF` muted), with a light/dark toggle. Monochrome navigation and chrome; OpenAI Blue (`#2C67C5`), Warm Amber (`#F6C543`), OpenAI Green (`#53B559`), OpenAI Orange (`#EE7C37`), and Signal Red (`#DE282F`) reserved strictly for status pills, alerts, and summary counts. Clean `6px`–`8px` card radii, pill badges/buttons, no drop shadows, no single-edge borders, no top page hairlines, and no gradients.
- `dashboard/src/api.ts`: Strict TypeScript API client (no `any`) and shared types for claims, claim detail, handlers, and instructions.
- `dashboard/src/components/QueueView.tsx` and updated `dashboard/src/App.tsx`:
  - Top navigation bar (`Claims queue`, `Agent instructions`, and light/dark theme toggle).
  - Status summary strip showing counts for `Waiting`, `In progress`, `Waiting for sign-off`, and `Decided`, acting as quick filters.
  - Queue table displaying all claims in order: claim ID (`JetBrains Mono`), summary, claim type, amount claimed (US dollars, e.g. `$420.00`), status pill, and decision/payout when available.
  - Automatic polling (e.g. every 2 seconds) while any claim is `in_progress` so live updates appear without refreshing.
- `dashboard/src/App.test.tsx`: Vitest + Testing Library unit tests for queue rendering, status filtering, US currency formatting, empty/error states, and theme toggle.

### Why this approach
- Plain CSS with custom properties avoids adding extra styling dependencies while mapping `docs/BRAND.md` cleanly and keeping bundle size tiny.
- Building the queue and shared API layer first establishes clean navigation and styling before adding the detail and instructions views.

### Success criteria
- [x] `npm run check:ts` passes (Prettier, ESLint, `tsc`, and Vitest with >= 80% coverage across `dashboard/`).
- [x] In the browser (checked with the Playwright MCP server against `npm run dev`), the queue page shows all 25 claims in order, accurate status counts, US dollar formatting, and clean status filters.
- [x] In the browser (Playwright MCP server), both light mode (`#FFFFFF` / `#F5F5F5`) and dark mode (`#000000` / `#181818`) match `docs/BRAND.md` with no console errors.

---

## Phase 5: Claim detail, live agent steps, handler sign-off, and read-only instructions

### What it builds
- `dashboard/src/components/ClaimDetailView.tsx`:
  - Full claim view reached by clicking any claim in the queue (with a back link to the queue).
  - Displays customer story, itemized expenses table with total claimed, supporting documents, policy & plan summary (plan, limits, add-ons, trip dates), and customer prior claim history.
  - Displays the agent's decision badge (`Approve`, `Decline`, `Refer`), payout in US dollars, payment state (`Paid` / `Waiting for sign-off` / `Not paid`), two-to-three-sentence reason, and cited policy section.
  - Displays the **step-by-step agent activity log** in chronological order, polling automatically while the claim is `in_progress`.
  - When status is `waiting_for_sign_off`, renders the **Handler sign-off** panel: handler selector (from `GET /api/handlers`) and `Sign off and pay` button that calls `POST /api/claims/{claim_id}/sign-off` and refreshes the claim to `Decided` / `Paid`.
- `dashboard/src/components/InstructionsView.tsx`:
  - Read-only view of the agent's instructions (`GET /api/instructions`) and the policy wording (`GET /api/policy-wording`), with no edit controls.
- Unit tests in `dashboard/src/components/ClaimDetailView.test.tsx` and `dashboard/src/components/InstructionsView.test.tsx` covering full claim rendering, step-by-step log display, handler sign-off submission, and read-only instructions rendering.

### Why this approach
- Separating `QueueView`, `ClaimDetailView`, and `InstructionsView` keeps each component small, readable, and easy to test above the 80% coverage threshold.
- Polling only when a claim is `in_progress` gives handlers a live view of what the agent is doing without unnecessary network traffic once a claim is settled.

### Success criteria
- [x] `npm run check:ts` passes (Prettier, ESLint, `tsc`, and Vitest with >= 80% coverage across `dashboard/`).
- [x] In the browser (checked with the Playwright MCP server), clicking `CLM-1001` displays the full story, 3 claimed items, supporting documents, policy details, and customer claim history.
- [x] In the browser (Playwright MCP server), a claim with recorded steps and a `waiting_for_sign_off` decision shows the step timeline and allows selecting a handler and clicking `Sign off and pay`, transitioning the claim to `Decided` and `Paid`.
- [x] In the browser (Playwright MCP server), the `Agent instructions` tab displays the instructions and policy wording read-only with no editable inputs.

---

## Phase 6: End-to-end Playwright tests, browser verification, and documentation

### What it builds
- `e2e/pilot.spec.ts` (alongside `e2e/health.spec.ts` updated if needed): Playwright end-to-end tests covering:
  - Dashboard loads the 25-claim queue and filters by status.
  - Opening a claim shows story, items, documents, policy, and customer history.
  - Simulated agent workflow via API (start -> steps -> decision > $1,000 -> blocked pay check -> handler sign-off in the UI) verifies live step visibility and the end-to-end sign-off flow.
  - Agent instructions page renders read-only instructions and policy wording.
- `docs/STATUS.md`: Updated with everything built in the pilot, how to start the app (`npm run dev`), how to run checks (`npm run check`), and how to run the agent from the command line (`uv run -m agent` and `uv run -m agent CLM-1001`).

### Why this approach
- Driving the E2E sign-off test through the real backend API and browser UI verifies the full stack—including the $1,000 payment block—without calling a live LLM or leaving mutated state behind.

### Success criteria
- [x] `npm run check` passes completely (Python `ruff format --check`, `ruff check`, `pyright`, `pytest` >= 80%; TypeScript `prettier`, `eslint`, `tsc`, `vitest` >= 80%; Playwright `e2e` tests).
- [x] Playwright MCP browser check verifies queue, claim detail, sign-off, and instructions pages in both light and dark modes with zero console or network errors.
- [x] `docs/STATUS.md` accurately documents the pilot architecture and all commands, including `uv run -m agent` and `uv run -m agent CLM-1001`.
