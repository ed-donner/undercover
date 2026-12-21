# Status

The pilot from `docs/SPEC.md`, built to `docs/PLAN.md`. Phase 1 of 6 is done.

## Built

- `backend/`: FastAPI on SQLite (`undercover.db` at the repo root, or the file in `UNDERCOVER_DB`). It seeds itself from `data/` on first start, with every claim waiting. Read operations: the queue, a claim, a policy, a customer's claim history, the policy wording and the handlers.
- `agent/`: the skeleton's entry point `run(claim_id, thread_id)`, with one tool that calls the health route
- `dashboard/`: the skeleton's page that shows whether the backend is up
- `e2e/`: one test of that page

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m backend.seed`: reset the database to the 25 waiting claims in `data/claims.json`
- `npm run check`: every check
