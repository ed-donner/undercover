# Plan: The UnderCover Pilot

This plan builds the UnderCover pilot as specified in `docs/SPEC.md`, adhering to `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/BRAND.md`, and `docs/PROCESS.md`.

## Architecture & Design Overview

The UnderCover pilot automates claims handling for UnderCover Travel Insurance. Claims handlers manage a queue across three policy tiers (Economy, Premium, First). The UnderCover Agent reads claims, policies, and policy wording, makes straight-through decisions (approve, decline, or refer), computes payouts, and cites relevant policy sections.

Key architectural boundaries:
- **Backend (`backend/`)**: FastAPI with SQLite database, initialized from `data/` (excluding `data/evals/`). Operations have an `operation_id`, single-line docstring, and no optional inputs. A hard business rule requires payouts over $1,000 to be blocked from payment until a human handler signs off.
- **Agent (`agent/`)**: LangChain `create_agent` connecting via OpenRouter using `openrouter/free` (or overridden via `MODEL_NAME`). The agent accesses claims, documents, and instructions exclusively through the backend API. Real model calls are never made in automated tests.
- **Dashboard (`dashboard/`)**: React, Vite, and TypeScript adhering to UnderCover brand guidelines (Instrument Sans/Serif, JetBrains Mono, Sea Green `#06D6A0`, Marigold `#FFC145`, Coral `#F78C6B`, Midnight `#073B4C`). Displays the queue, claim details, step-by-step agent activity, read-only instructions, and handler sign-off controls.
- **Verification (`e2e/`)**: Playwright end-to-end test suite and >=80% test coverage across both Python and TypeScript.

---

## Phase 1: Database and Backend Seed Data

### What we build
A SQLite database layer in `backend/` initialized from `data/` seed files (`company.json`, `plans.json`, `policies.json`, `customers.json`, `handlers.json`, `claims.json`, `policy_wording.md`). REST API endpoints to serve the claims queue, claim details, policy wording, and agent instructions.

### Why this approach
Starting with a clean SQLite persistence layer and seeding it from the insurer's records gives the backend an authoritative source of truth. Exposing read endpoints first provides the exact API contracts required by both the agent tools and dashboard in subsequent phases, without prematurely coupling business logic.

### Success criteria
- [x] Database initialization module loads all 25 seed claims, customers, policies, plans, handlers, and policy wording on startup without touching `data/evals/`.
- [x] `GET /api/claims` returns all claims in the queue with status, amount claimed, claimant name, and policy reference.
- [x] `GET /api/claims/{claim_id}` returns complete claim details, customer claim history, policy limits, and attached documents.
- [x] `GET /api/policy-wording` returns the full Markdown text of `data/policy_wording.md`.
- [x] `GET /api/instructions` returns the current agent instructions.
- [x] All FastAPI endpoints have explicit `operation_id` attributes, single-line docstrings, and no optional inputs.
- [x] Backend test suite achieves >=80% coverage on new modules: `uv run pytest backend/tests/test_claims_api.py`.
- [x] Type check and lint pass: `uv run ruff check backend` and `pyright backend`.

---

## Phase 2: Claims Decision & Payment Guardrail API

### What we build
Claim status lifecycle management and decision endpoints:
1. Status transition tracking: `waiting` -> `in_progress` -> `waiting_for_signoff` or `decided`.
2. Decision recording endpoint (`POST /api/claims/{claim_id}/decision`) accepting decision (`approve`, `decline`, `refer`), payout amount, reasoning, and policy section citation.
3. Handler sign-off endpoint (`POST /api/claims/{claim_id}/sign-off`) allowing handlers to approve payouts exceeding $1,000.
4. Independent payment operation (`POST /api/claims/{claim_id}/pay`) that strictly enforces the > $1,000 approval limit: attempts to pay over $1,000 without prior sign-off fail with a `400 Bad Request`.
5. Step activity logging endpoints (`POST /api/claims/{claim_id}/steps` and `GET /api/claims/{claim_id}/steps`) to store agent reasoning steps.

### Why this approach
The $1,000 payout sign-off barrier is a safety rule specified in `docs/SPEC.md`. Separating the payment action from the decision action and enforcing sign-off at the backend layer guarantees that no agent can bypass the limit, even if given payment tools.

### Success criteria
- [x] `POST /api/claims/{claim_id}/decision` updates claim state to `waiting_for_signoff` if approved with payout > $1,000, or `decided` if payout <= $1,000, declined, or referred.
- [x] `POST /api/claims/{claim_id}/pay` successfully records payment for approved claims <= $1,000.
- [x] `POST /api/claims/{claim_id}/pay` for claims > $1,000 returns HTTP 400 with a descriptive error when handler sign-off is missing.
- [x] `POST /api/claims/{claim_id}/sign-off` records the handler sign-off and allows subsequent payment execution.
- [x] `GET /api/claims/{claim_id}/steps` returns chronological steps recorded during claim evaluation.
- [x] Unit tests verify every state transition and guardrail scenario with >=80% coverage: `uv run pytest backend/tests/test_decisions.py`.
- [x] Lint and type checks pass: `uv run ruff check backend` and `pyright backend`.

---

## Phase 3: UnderCover Agent & Backend Tools Integration

### What we build
An UnderCover Agent in `agent/` utilizing LangChain's `create_agent`. The agent interacts with UnderCover only via backend API client tools (`get_claim`, `get_policy_wording`, `record_step`, `decide_claim`, `request_payment`). Its system prompt instructs it to evaluate claims against policy wording, calculate exact payouts, cite policy clauses, and articulate concise 2-3 sentence explanations.

### Why this approach
Per `docs/TECH_STACK.md`, the agent must reach claims and instructions only through the backend API. Using standardized tools wrapping HTTP calls ensures loose coupling. Providing a mock/stub LLM in tests verifies that prompt orchestration, tool invocation, and error handling work deterministically without external API dependencies or token costs.

### Success criteria
- [x] Agent entry point `run(claim_id, thread_id, llm)` in `agent/main.py` coordinates tools to inspect claims and record decisions.
- [x] Agent tools use `httpx` to interact solely with backend endpoints.
- [x] System prompt enforces decision schema: decision outcome, payout calculation, 2-3 sentence explanation, and exact policy wording citation.
- [x] When evaluating approved claims over $1,000, agent handles the approval state and notes sign-off requirement without crashing when payments are held.
- [x] Unit tests with a stub chat model simulate full claim approval, decline, refer, and > $1,000 approval workflows: `uv run pytest agent/tests/test_agent.py`.
- [x] Agent test coverage reaches >=80%: `uv run pytest agent/`.
- [x] Lint and type checks pass: `uv run ruff check agent` and `pyright agent`.

---

## Phase 4: Dashboard Queue & Claim Detail Interface

### What we build
React frontend components adhering to `docs/BRAND.md`:
1. Typography integration (Instrument Sans, Instrument Serif, JetBrains Mono) and brand color palette (Sea Green `#06D6A0`, Marigold `#FFC145`, Coral `#F78C6B`, Cerulean `#118AB2`, Midnight `#073B4C`, Sea Mist `#CDD8DB`, light background `#F0F4F5`, dark background `#04232E`).
2. Queue Table view showing claims, statuses (`waiting`, `in_progress`, `waiting_for_signoff`, `decided`), policy tiers, claimed amounts, and status badges.
3. Detailed Claim View displaying customer history, policy terms, claimed items, and customer statements in rounded panels without heavy outlines.
4. Read-only Agent Instructions modal or view.

### Why this approach
Handlers need a clean, legible operational dashboard. Building the presentation layer with strict TypeScript types aligned with backend schemas ensures UI reliability before wiring dynamic actions.

### Success criteria
- [x] Dashboard displays UnderCover branding, typography, and color tokens correctly in light and dark mode.
- [x] Claims queue displays all seeded claims with correct status badge colors (Sea Green for decided, Marigold for waiting sign-off, Coral for in progress, Cerulean for waiting).
- [x] Selecting a claim displays full details: customer story, claimed items, policy details, and deductible.
- [x] Read-only view presents the agent's instructions as fetched from `GET /api/instructions`.
- [x] Vitest unit tests verify UI rendering and navigation with >=80% coverage: `npm run check:ts`.
- [x] Zero TypeScript errors and zero ESLint/Prettier warnings.

---

## Phase 5: Agent Live Activity & Handler Sign-off Workflow

### What we build
Interactive workflow features in the dashboard:
1. "Run Agent" trigger to process a pending claim and stream/poll step-by-step progress from `GET /api/claims/{claim_id}/steps`.
2. Decision summary card displaying the outcome (`approved`, `declined`, `referred`), payout amount in USD format (e.g., `$1,250.00`), policy section citation, and explanation.
3. Handler Sign-off action button for claims in `waiting_for_signoff` status, enabling payment completion.
4. Auto-refresh / polling mechanism to keep queue status in sync during agent execution.

### Why this approach
The operations team must see what the agent is doing step by step as it works, and handlers need an immediate, frictionless mechanism to sign off on high-value claims. Integrating these views directly into the claim detail panel completes the human-in-the-loop workflow.

### Success criteria
- [x] Clicking "Run Agent" on a waiting claim triggers agent processing and displays live progress steps.
- [x] Step-by-step reasoning log shows each action taken by the agent in JetBrains Mono font.
- [x] Approved claim with payout > $1,000 displays a prominent "Waiting for Sign-Off" alert banner and enables the "Sign Off" button for handlers.
- [x] Clicking "Sign Off" transitions status to `decided` and completes payment.
- [x] Vitest tests verify agent triggering, step rendering, and sign-off interactions with >=80% coverage: `npm run check:ts`.

---

## Phase 6: End-to-End Tests & Final Verification

### What we build
Comprehensive Playwright end-to-end tests in `e2e/` covering complete user and agent journeys:
1. Claims queue inspection and status filtering.
2. Viewing read-only agent instructions.
3. Running the agent on a claim and observing step-by-step output.
4. Full sign-off workflow for a claim with payout over $1,000.
5. Overall quality gate verification.

### Why this approach
End-to-end testing confirms that backend SQLite persistence, FastAPI validation, LangChain agent tooling, and React dashboard interactions function cohesively in a real browser environment.

### Success criteria
- [x] Playwright test suite passes: `npx playwright test`.
- [x] E2E tests verify:
  - Queue loads with 25 seed claims.
  - Handler views read-only agent instructions.
  - Handler inspects a claim and runs the agent.
  - Handler signs off an over-$1,000 approved claim, transitioning it to decided.
- [x] Full quality check command succeeds cleanly: `npm run check` (encompassing Python ruff, pyright, pytest with 80% coverage, TypeScript prettier, eslint, tsc, vitest with 80% coverage, and Playwright e2e).
- [x] `docs/STATUS.md` is updated to reflect all completed features and run instructions.
