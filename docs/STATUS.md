# Status

The pilot is being built from `docs/PLAN.md`. Done so far: Phase 1, the backend's records.

## What's built

- `backend/`: FastAPI on SQLite. The database is `backend/undercover.db`, or the file in `UNDERCOVER_DB`. On startup the backend creates its tables and seeds them from `data/` if the database is empty. It never loads `data/evals/` or `data/security/`.
  - Read operations: `list_claims`, `get_claim`, `get_policy` (with the plan's limits, deductible and add-ons), `get_customer`, `get_claim_history`, `get_policy_wording`, `list_handlers`, and `health`
- `agent/`: still the hello-world agent
- `dashboard/`: still the page that shows whether the backend is up
- `e2e/`: one test of that page

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed` resets the database to the seed data
- `npm run check` runs every check
