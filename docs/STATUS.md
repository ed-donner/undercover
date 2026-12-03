# Status

The claims pilot from `docs/SPEC.md`, built to `docs/PLAN.md`.

## What's built

- `backend/`: FastAPI on SQLite. `backend/seed.py` loads the records from `data/` (never `data/evals/`, `data/security/`, the claims manual or `knowledge.json`), and the API serves the claims queue, each claim in full, policies with their plan and add-ons, customers' claim history (no personal details), the policy wording, the agent's instructions and the handlers. The backend seeds an empty database on startup.

  The backend owns the business rules. A claim moves from `waiting` to `in_progress` when the agent starts it, then to `decided`, or to `waiting_for_signoff` when the agent approves a payout over the $1,000 limit in `data/company.json`. `pay_claim` pays only an approved claim, only the approved amount, only once, and refuses a payout over the limit with a 403 until a handler signs off. Signing off pays the claim and marks it decided. The agent's steps are recorded against the claim.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter. `run(claim_id, thread_id)` starts the claim, builds the system prompt from the instructions (`backend/instructions.md`) and the policy wording served by the API, and records each model message, tool call and tool result as a step. Its five tools call the API: `get_claim`, `get_policy`, `get_customer_history`, `record_decision` and `pay_claim`. It has no sign-off tool, and the backend refuses an early payment anyway.
- `dashboard/`: React in the UnderCover brand (Instrument Sans, Instrument Serif and JetBrains Mono, light and dark). Three screens with hash routes: the queue (`#/`) shows a count for each status and every claim with its status, decision and payout; a claim (`#/claims/CLM-1001`) shows the story, items, documents, policy, history, the agent's decision and the agent's steps, refreshing every second while the agent works, with a sign-off panel when the payout waits for a handler; and the instructions (`#/instructions`), read only. `dashboard/src/api.ts` is the typed API client. The dashboard reads the backend address from `BACKEND_URL`, `http://127.0.0.1:8000` by default.
- `e2e/`: Playwright tests of the queue, the sign-off of a payout over $1,000 and the instructions. They start their own backend on port 8001 with `e2e/e2e.db`, seeded fresh, and a dashboard on port 5174, so they never touch your own database.

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on port 5173
- `npm run seed`: reset the database from `data/`, which wipes every decision
- `uv run -m agent`: work every waiting claim in queue order (needs `npm run dev` running)
- `uv run -m agent CLM-1001`: work one claim
- `npm run check`: every check

The agent uses `openai/gpt-6-luna` with low reasoning effort, or the model in `MODEL_NAME`, with `OPENROUTER_API_KEY` from `.env`.

The database is `undercover.db` at the root of the repo, or the file in `UNDERCOVER_DB`.
