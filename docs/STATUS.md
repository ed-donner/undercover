# Status

Pilot, phase 1 of 5 done.

## Built

- `backend/`: FastAPI and SQLite, seeded from `data/` on first start (not `data/evals/` or `data/security/`). Read operations for claims, policies, customers, plans, handlers, settings, the policy wording and the agent's instructions (`backend/instructions.md`). The database is `backend/undercover.db`, or the file in `UNDERCOVER_DB`.
- `agent/`: still the hello-world agent.
- `dashboard/`: still the health page.

## Run

- `npm run dev`: backend on port 8000 and dashboard on port 5173
- `npm run check`: every check

## Not built yet

Decisions, sign-off and payments, the real agent, the dashboard screens.
