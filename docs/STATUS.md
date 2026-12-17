# Status

The claims pilot from `docs/SPEC.md`, built to `docs/PLAN.md`. Phase 1 of 6 is done.

## Built

- `backend/`: FastAPI on SQLite (`backend/undercover.db`, not in git). On first start it creates the database and seeds it from `data/`. It never reads `data/evals/` or `data/security/`. The read API covers the queue, claims, policies with their plan limits, customers' claim history (without contact details), the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers.
- `agent/`: the hello-world skeleton, still to build
- `dashboard/`: the hello-world skeleton, still to build
- `e2e/`: one test of the skeleton page

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed`: reset the database to the seed data
- `npm run check`: run every check
