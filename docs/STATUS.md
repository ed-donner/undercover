# Status

The claims pilot, built in phases from `docs/PLAN.md`.

## Built

- `backend/`: FastAPI and SQLite. The database (`UNDERCOVER_DB`, default `backend/undercover.db`) is seeded from `data/` on first start. Read routes for the queue, claims, policies, customers, the policy wording, the handlers and the agent's instructions (`backend/instructions.md`). Workflow routes to start a claim, record the agent's steps, record a decision, pay and sign off. A payout over $1,000 cannot be paid until a handler signs off.
- `agent/`: the skeleton's entry point `run(claim_id, thread_id)`.
- `dashboard/`: one page that shows whether the backend is up.
- `e2e/`: one test of that page.

## Commands

- `npm run dev`: start the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed`: reset the database to the records in `data/`
- `npm run check`: every check
