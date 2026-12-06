# Status

The claims pilot is being built from `docs/PLAN.md`.

## Built

- `backend/`: FastAPI and SQLite. The database (`undercover.db`, or the path in `UNDERCOVER_DB`) is seeded from `data/` when the backend starts and it doesn't exist yet, leaving out the answer key and the security claim. Read operations: claims, a claim in full, policies with their plan, a customer's claim history, the policy wording, the agent's instructions and the handlers. Write operations: start a claim, record the agent's steps, record a decision, pay a claim and sign off. A claim is waiting, in progress, waiting for sign-off or decided. A payout over $1,000 can't be paid until a handler signs off.
- `agent/`: the hello-world skeleton, `run(claim_id, thread_id)`.
- `dashboard/`: the hello-world page that shows whether the backend is up.
- `e2e/`: one test of that page.

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed`: rebuild the database from `data/`, putting every claim back in the queue
- `npm run check`: run every check
