# Status

The pilot is being built from `docs/PLAN.md`. Done so far: Phases 1 to 5, the backend, the UnderCover Agent and the dashboard.

## What's built

- `backend/`: FastAPI on SQLite. The database is `backend/undercover.db`, or the file in `UNDERCOVER_DB`. On startup the backend creates its tables and seeds them from `data/` if the database is empty. It never loads `data/evals/` or `data/security/`.
  - Read operations: `list_claims`, `get_claim`, `get_policy` (with the plan's limits, deductible and add-ons), `get_customer`, `get_claim_history`, `get_policy_wording`, `list_handlers`, and `health`
  - Workflow: `run_agent`, `start_claim`, `release_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off` and `get_instructions`
  - Claim states: `waiting`, `in_progress`, `awaiting_signoff` and `decided`. An approve over $1,000.00 is held at `awaiting_signoff`, and `pay_claim` refuses it until a handler signs off; the sign-off releases the payment
  - Claims left `in_progress` go back to `waiting` when the backend starts
  - The agent's instructions are in `backend/instructions.md`
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter. `run(claim_id, thread_id)` starts the claim, fetches its instructions from the backend and works the claim with six tools that call the API: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, and `record_decision` and `pay_claim`, which are bound to the run's claim. It records each step with the backend. If a run fails or ends without a decision, the claim goes back to `waiting`
- `dashboard/`: React, Vite and TypeScript in the UnderCover brand, with light and dark modes
  - Queue (`#/`): a count of claims in each state and a table of the claims with their decisions, refreshed every three seconds
  - Claim (`#/claims/CLM-1001`): the claim in full, its policy and the customer's earlier claims; the decision with its payout, calculation, reason, policy section and payment status; a Run agent button on a waiting claim; the agent's steps on its latest run, refreshed every second; and, for a payout over $1,000.00, a sign-off where a handler picks their name
  - Agent instructions (`#/instructions`): the agent's instructions, read only
- `e2e/`: one test of that page

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed` resets the database to the seed data
- `uv run -m agent CLM-1001` runs the agent on one claim, with the backend running. It uses `openai/gpt-6-luna`, or the model in `MODEL_NAME`
- `npm run check` runs every check
