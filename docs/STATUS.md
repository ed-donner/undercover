# Status

The pilot is being built from `docs/PLAN.md`. Done so far: Phases 1 and 2, the backend's records and the claim workflow.

## What's built

- `backend/`: FastAPI on SQLite. The database is `backend/undercover.db`, or the file in `UNDERCOVER_DB`. On startup the backend creates its tables and seeds them from `data/` if the database is empty. It never loads `data/evals/` or `data/security/`.
  - Read operations: `list_claims`, `get_claim`, `get_policy` (with the plan's limits, deductible and add-ons), `get_customer`, `get_claim_history`, `get_policy_wording`, `list_handlers`, and `health`
  - Workflow: `start_claim`, `release_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off` and `get_instructions`
  - Claim states: `waiting`, `in_progress`, `awaiting_signoff` and `decided`. An approve over $1,000.00 is held at `awaiting_signoff`, and `pay_claim` refuses it until a handler signs off; the sign-off releases the payment
  - Claims left `in_progress` go back to `waiting` when the backend starts
  - The agent's instructions are in `backend/instructions.md`
- `agent/`: still the hello-world agent
- `dashboard/`: still the page that shows whether the backend is up
- `e2e/`: one test of that page

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed` resets the database to the seed data
- `npm run check` runs every check
