# Status

The claims pilot from `docs/SPEC.md`, built to `docs/PLAN.md`.

## What's built

- `backend/`: FastAPI on SQLite. `backend/seed.py` loads the records from `data/` (never `data/evals/`, `data/security/`, the claims manual or `knowledge.json`), and the API serves the claims queue, each claim in full, policies with their plan and add-ons, customers' claim history (no personal details), the policy wording, the agent's instructions and the handlers. The backend seeds an empty database on startup.

  The backend owns the business rules. A claim moves from `waiting` to `in_progress` when the agent starts it, then to `decided`, or to `waiting_for_signoff` when the agent approves a payout over the $1,000 limit in `data/company.json`. `pay_claim` pays only an approved claim, only the approved amount, only once, and refuses a payout over the limit with a 403 until a handler signs off. Signing off pays the claim and marks it decided. The agent's steps are recorded against the claim.
- `agent/`: the skeleton entry point `run(claim_id, thread_id)`, with one tool that calls the health route
- `dashboard/`: one page that shows whether the backend is up
- `e2e/`: one test of that page

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on port 5173
- `npm run seed`: reset the database from `data/`, which wipes every decision
- `npm run check`: every check

The database is `undercover.db` at the root of the repo, or the file in `UNDERCOVER_DB`.
