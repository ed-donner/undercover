# Status

The pilot is being built from `docs/PLAN.md`. Phases 1 and 2 of 6 are done.

## Built so far

- `backend/`: FastAPI on SQLite. The database is `backend/undercover.db` (or the file in `UNDERCOVER_DB`), seeded from `data/`, and the backend seeds it on startup if it's missing. Read operations: the claims queue, a claim, a policy, a customer's claim history (without contact details), the policy wording and the handlers. Operations that change a claim: start it, record a decision, pay it and sign it off, plus the agent's steps on each claim. The claim rules are in `backend/store.py`: an approval over $1,000 waits for a handler's sign-off, and `pay` refuses its payment (403) until then.
- `agent/`: the skeleton's entry point `run(claim_id, thread_id)`, with one tool that calls the health route
- `dashboard/`: one page that shows whether the backend is up
- `e2e/`: one test of that page

## Commands

- `npm run dev`: starts the backend (port 8000) and the dashboard (http://localhost:5173)
- `uv run -m backend.seed`: rebuilds the database from `data/`, with every claim waiting
- `npm run check`: runs every check
