# Status

The pilot is being built from `docs/PLAN.md`. Done so far:

- Phase 1: the database and the read API. `backend/` holds the claims queue in SQLite, seeded from `data/` (never `data/evals/` or `data/security/`), and serves the claims, policies, customers, handlers, policy wording and the agent's instructions.

Still the skeleton: the agent, the dashboard and the end-to-end tests.

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend and the dashboard
- `uv run -m backend.seed`: rebuild the database (`undercover.db`, or the file in `UNDERCOVER_DB`) from `data/`
- `npm run check`: every check
