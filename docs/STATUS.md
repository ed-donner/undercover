# Status

The claims pilot in `docs/PLAN.md` is in progress: phase 1 of 6 is done.

## Running it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m backend.seed` rebuilds the database from `data/`, putting every claim back to waiting.

## Built

- `backend/`: a SQLite database at `undercover.db` (or the path in `UNDERCOVER_DB`), seeded from `data/` on startup when it is missing. It never reads `data/evals/`. Read operations: `health`, `list_claims`, `get_claim`, `get_policy_wording`, `get_instructions` and `list_handlers`. A test checks every operation has an `operation_id`, a one-line docstring and no optional inputs.
- `agent/`: still the hello-world skeleton, `run(claim_id, thread_id)` with one tool that calls the health route.
- `dashboard/`: still one page that shows whether the backend is up.
- `e2e/`: one test of that page.
