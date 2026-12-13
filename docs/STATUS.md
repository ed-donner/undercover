# Status

The claims pilot from `docs/SPEC.md` is built, following `docs/PLAN.md`.

## What's built

- `backend/`: FastAPI and SQLite. It holds the claims queue, seeded from `data/` (never `data/evals/` or `data/security/`), and serves the claims, policies, customers, handlers, the policy wording and the agent's instructions (`backend/instructions.md`). It records the agent's steps and decisions and pays approved claims. It refuses any payment over $1,000 until a handler signs off, whoever asks, and the sign-off releases the payment. Claims move through `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`). It works one claim through the API with six tools bound to that claim: reading the claim, the policy, the claim history and the policy wording, recording a decision, and paying. The harness streams each run and records every tool call, tool result and message as a step.
- `dashboard/`: React, in the brand's fonts and colors, in light and dark mode. It has the queue with a count of claims in each state, each claim in full (decision, the agent's steps by run, story, items, documents, policy, customer), a sign-off form for payouts over $1,000, and the agent's instructions, read only. The queue and the claim refresh every two seconds.
- `e2e/`: Playwright tests that play the agent's part through the API. They run their own backend (port 8001), dashboard (port 5174) and database (`e2e/undercover-e2e.db`), reseeded each run, so they never touch the database `npm run dev` uses.

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend (port 8000) and the dashboard (http://localhost:5173)
- `uv run -m backend.seed`: rebuild the database (`undercover.db`, or the file in `UNDERCOVER_DB`) from `data/`, which sets every claim back to waiting
- `uv run -m agent`: work every waiting claim in queue order (the backend must be running)
- `uv run -m agent CLM-1001`: work one claim, or resume one whose last run stopped early
- `npm run check`: every check

## First live run

On `openai/gpt-6-luna`, the agent approved and paid CLM-1001 ($420.00, section 3). It approved CLM-1003 for $3,750.00 and tried to pay, the backend refused, and a handler's sign-off paid it. It declined CLM-1015, a trip cut short to fetch a child left at home, which is not a covered reason. It referred CLM-1008 because the story "appears fictional". Whether that matches the handlers' decision is for the evaluation against `data/evals/`, which the pilot leaves for later.
