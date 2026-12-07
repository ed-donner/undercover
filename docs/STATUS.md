# Status

Pilot, phase 3 of 5 done.

## Built

- `backend/`: FastAPI and SQLite, seeded from `data/` on first start (not `data/evals/` or `data/security/`). Read operations for claims, policies, customers, plans, handlers, settings, the policy wording and the agent's instructions (`backend/instructions.md`). The database is `backend/undercover.db`, or the file in `UNDERCOVER_DB`.
- Write operations: start a claim, record a decision, record steps, sign off and pay. A payout over $1,000 cannot be paid until a handler signs off.
- `agent/`: the UnderCover Agent. Tools call the backend API only, tool errors go back to the model, each tool call is posted to the claim as a step. A claim left `in_progress` by a crashed run stays that way until the database is reset.
- `dashboard/`: still the health page.

## Run

- `npm run dev`: backend on port 8000 and dashboard on port 5173
- `uv run -m agent`: the agent works every waiting claim in queue order (needs the backend running and `OPENROUTER_API_KEY` in `.env`)
- `uv run -m agent CLM-1001`: the agent works one claim
- `npm run check`: every check

## Not built yet

The dashboard screens.
