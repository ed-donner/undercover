# UnderCover Pilot

Repository: https://github.com/j053noir/undercover

## What We Built

We planned and implemented the UnderCover claims pilot across six phases in `docs/PLAN.md`:

- **Backend (`backend/`)**: FastAPI and SQLite (`backend/db.py`, `backend/schemas.py`, `backend/main.py`) seeded from `data/` (25 claims, policies, customers, plans, handlers, policy wording, and agent instructions) while keeping `data/evals/` isolated. Implemented the claim lifecycle (`waiting`, `in_progress`, `waiting_for_signoff`, `decided`), step activity logging, decision recording, handler sign-off, background agent runs (`POST /api/claims/{claim_id}/run`), and a separate payment endpoint (`POST /api/claims/{claim_id}/pay`) that blocks payouts over $1,000.00 until signed off.
- **Agent (`agent/`)**: LangChain `create_agent` in `agent/main.py` configured with `openrouter/free` via `MODEL_NAME` and accessing claims, policy wording, and instructions exclusively through the backend API (`get_claim`, `get_policy_wording`, `record_step`, `decide_claim`, `request_payment`). Tested deterministically with a stub chat model.
- **Dashboard (`dashboard/`)**: React, Vite, and TypeScript interface styled with UnderCover brand tokens (Instrument Sans, Instrument Serif, JetBrains Mono, Sea Green, Marigold, Coral, Cerulean, Raspberry, and light/dark themes). Displays the 25-claim queue, full claim details, read-only agent instructions modal, live step-by-step agent activity, decision summary card, `DecisionBadge` alongside `StatusBadge`, and the handler sign-off workflow.
- **Verification (`e2e/`, `npm run check`)**: Added backend, agent, dashboard, and Playwright E2E tests (`e2e/pilot.spec.ts`), passing `npm run check` (18 Python tests at 97.25% coverage, 4 Vitest tests at 94.26% statement coverage, and 4 Playwright E2E tests).

## Takeaways

- **Enforce guardrails in the backend, not just in prompts**: Blocking payouts over $1,000.00 in `POST /api/claims/{claim_id}/pay` guarantees the rule holds even if an agent attempts to pay before handler sign-off.
- **Decouple the agent via typed APIs and stub models**: Routing all agent reads and writes through the backend API and testing with a stub model keeps tests fast, deterministic, and free of live LLM calls.
- **Keep E2E tests idempotent**: Resetting claim state before running browser workflows prevents persistent SQLite state from breaking repeated `npm run check` runs.
