# Status

The claims pilot from `docs/SPEC.md`, built to `docs/PLAN.md`. Phases 1 and 2 of 6 are done.

## Built

- `backend/`: FastAPI on SQLite (`backend/undercover.db`, not in git). On first start it creates the database and seeds it from `data/`. It never reads `data/evals/` or `data/security/`. The read API covers the queue, claims, policies with their plan limits, customers' claim history (without contact details), the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers.
  - The write API covers starting a claim, logging the agent's steps, recording a decision (approve, decline or refer, with the payout, reason and policy section), paying, and a handler's sign-off.
  - Claim states: `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. A referral is a decided claim with the outcome refer. An approval stays in progress until it's paid.
  - The $1,000 rule: a payment over `payout_approval_limit` is refused (403) until a handler signs off, and signing off pays it. Payments must match the approved payout and happen once.
- `agent/`: the hello-world skeleton, still to build
- `dashboard/`: the hello-world skeleton, still to build
- `e2e/`: one test of the skeleton page

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed`: reset the database to the seed data
- `npm run check`: run every check
