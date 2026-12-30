# UnderCover Claims Pilot

Repository: https://github.com/mehdi-mirzapour/undercover/tree/week1day3-mehdi

## What was built

The Week 1 Day 3 pilot for UnderCover Travel Insurance was planned in `docs/PLAN.md` across six phases and implemented end to end:

1. **SQLite database and read-only API (`backend/`)**: Idempotently seeds `data/undercover.db` from `data/` (excluding `data/evals/` and `data/claims_manual.md`) and exposes endpoints for claims, policies, customers, policy wording, agent instructions, and handlers. Every route defines an `operation_id`, a one-line docstring, and required-only inputs.
2. **Claim lifecycle, payment guard, and sign-off API (`backend/`)**: Adds `start`, `steps`, `decision`, a separate `pay` operation that blocks payouts over $1,000 with HTTP 403 until a handler signs off, and `sign-off` to release payment.
3. **UnderCover Agent and CLI runner (`agent/`)**: Uses LangChain `create_agent` on OpenRouter (`openai/gpt-6-luna` with low reasoning effort by default, or `MODEL_NAME`), reads its instructions and all claim data strictly through the backend API, logs step-by-step activity, and runs via `uv run -m agent` or `uv run -m agent CLM-1001`.
4. **Branded dashboard (`dashboard/`)**: Built with React, Vite, and strict TypeScript following `docs/BRAND.md`, with an auto-refreshing claims queue, status counters and filters, full claim/policy/customer history views, live agent activity steps, handler sign-off for over-limit payouts, and a read-only instructions screen.
5. **Verification (`e2e/`, `pytest`, `vitest`)**: All checks pass via `npm run check` — Python tests at 99.07% coverage (14 tests using a stub model), TypeScript tests at 81.09% statement coverage (4 tests), and Playwright end-to-end tests (2 tests) covering the queue, claim detail, read-only instructions, 403 payment guard, and handler sign-off flow.

## Key takeaways

- **Enforce business rules in code, not only in prompts**: Putting the $1,000 payout limit inside a dedicated `POST /api/claims/{claim_id}/pay` endpoint guarantees the system blocks unauthorized payments even if the model attempts to pay.
- **Keep the agent API-only**: Routing all data reads, writes, and instructions through FastAPI isolates the agent from local files (including `data/evals/`) and makes unit testing with `TestClient` and a stub model straightforward.
- **Watch out for parallel tool calls in LangGraph**: Returning dependent tool calls (`record_decision` and `pay_claim`) in the same model turn runs them concurrently; separating them into sequential turns avoids race conditions.
- **Phase-by-phase commits with pre-commit hooks**: Committing after each phase with `lefthook` running formatting, linting, type checks, and tests caught small issues early and kept every stage verifiable.
