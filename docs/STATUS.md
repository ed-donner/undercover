# Status

The claims pilot in `docs/PLAN.md` is in progress: phases 1 to 5 of 6 are done.

## Running it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m backend.seed` rebuilds the database from `data/`, putting every claim back to waiting.
- `uv run -m agent` works every waiting claim in queue order, printing one line per claim and then the counts. `uv run -m agent CLM-1001` works one claim. Both need the backend running and `OPENROUTER_API_KEY` in `.env`, and use `openai/gpt-6-luna` unless `MODEL_NAME` is set.

## Built

- `backend/`: a SQLite database at `undercover.db` (or the path in `UNDERCOVER_DB`), seeded from `data/` on startup when it is missing. It never reads `data/evals/`. Read operations: `health`, `list_claims`, `get_claim`, `get_policy_wording`, `get_instructions` and `list_handlers`. Workflow operations: `start_claim`, `add_step`, `record_decision`, `pay_claim` and `sign_off_claim`. A claim moves from waiting to in progress to decided, or to awaiting sign-off when an approval pays more than the limit in `company.json` ($1,000). `pay_claim` refuses such a payout with a 409 until a handler signs off, and the sign-off pays it. It also refuses a claim that was not approved, a different amount and a second payment. A test checks every operation has an `operation_id`, a one-line docstring and no optional inputs.
- `agent/`: `run(claim_id, thread_id)` starts the claim, fetches its instructions from the backend (`backend/instructions.md`) and works it with four tools that call the API: `get_claim`, `get_policy_wording`, `record_decision` and `pay_claim`. Every tool call, tool result and message is recorded as a step. `work_queue()` runs it on each claim in turn and carries on past a claim that fails.
- `dashboard/`: the queue (`/`), with counts by status and a line per claim, refreshing every three seconds. A claim in full (`/claims/:claimId`): the story, items, documents, policy, the customer's earlier claims, and the decision with its payment state. The agent's steps appear as it works: tool calls with their inputs, tool results folded until clicked, and its messages. The page refreshes every two seconds until the claim is settled and the agent's final reply is in. A claim waiting for sign-off has a form where a handler signs off, which pays it. The agent's instructions (`/instructions`), read only. An unknown claim shows "Claim not found". Styled to `docs/BRAND.md`, in light and dark mode by the system setting.
- `e2e/`: one test of that page.
