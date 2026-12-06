# Status

The claims pilot in `docs/PLAN.md` is built: all six phases are done.

## Running it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m backend.seed` rebuilds the database from `data/`, putting every claim back to waiting.
- `uv run -m agent` works every waiting claim in queue order, printing one line per claim, such as `CLM-1001  approve  $420.00`, and then the counts. `uv run -m agent CLM-1001` works one claim. Both need the backend running and `OPENROUTER_API_KEY` in `.env`, and use `openai/gpt-6-luna` unless `MODEL_NAME` is set, such as `MODEL_NAME=openrouter/free`.
- `npm run check` runs every check: ruff, pyright and pytest; Prettier, ESLint, tsc and vitest; and the Playwright end-to-end tests.

## Built

- `backend/`: a SQLite database at `undercover.db` (or the path in `UNDERCOVER_DB`), seeded from `data/` on startup when it is missing. It never reads `data/evals/`. Read operations: `health`, `list_claims`, `get_claim`, `get_policy_wording`, `get_instructions` and `list_handlers`. Workflow operations: `start_claim`, `add_step`, `record_decision`, `pay_claim` and `sign_off_claim`. A claim moves from waiting to in progress to decided, or to awaiting sign-off when an approval pays more than the limit in `company.json` ($1,000). `pay_claim` refuses such a payout with a 409 until a handler signs off, and the sign-off pays it. It also refuses a claim that was not approved, a different amount and a second payment. `get_claim` leaves out the customer's contact details. A test checks every operation has an `operation_id`, a one-line docstring and no optional inputs.
- `agent/`: `run(claim_id, thread_id)` starts the claim, fetches its instructions from the backend (`backend/instructions.md`) and works it with four tools that call the API: `get_claim`, `get_policy_wording`, `record_decision` and `pay_claim`. Every tool call, tool result and message is recorded as a step. `work_queue()` runs it on each claim in turn and carries on past a claim that fails.
- `dashboard/`: the queue (`/`), with counts by status and a line per claim, refreshing every three seconds. A claim in full (`/claims/:claimId`): the story, items, documents, policy, the customer's earlier claims, the decision with its payment state, and the agent's steps as it works: tool calls with their inputs, tool results folded until clicked, and its messages. The page refreshes every two seconds until the claim is settled and the agent's final reply is in. A claim waiting for sign-off has a form where a handler signs off, which pays it. The agent's instructions (`/instructions`), read only. An unknown claim shows "Claim not found". Styled to `docs/BRAND.md`, in light and dark mode by the system setting.
- `e2e/`: tests of the queue, a claim, the instructions, an unknown claim, the claim page following the agent at work, and a handler signing off a held payout. Playwright runs its own backend on port 8001 with `e2e/undercover.db`, seeded fresh, and its own dashboard on port 5174, so it runs next to `npm run dev` without touching its database.

## Last live run

On December 6, 2026, `uv run -m agent` with `openai/gpt-6-luna` worked all 25 claims in 10 minutes 28 seconds: 16 approve, 5 decline and 4 refer, with no failures. Three approvals were over $1,000 and wait for sign-off (CLM-1003, CLM-1008 and CLM-1011); every other approval was paid its payout. These decisions have not been scored against the handlers' decisions in `data/evals/`.
