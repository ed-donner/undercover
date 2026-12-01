# Status

The pilot is built, from `docs/PLAN.md`: the backend, the UnderCover Agent and the dashboard, with every check passing.

The harness (`docs/HARNESS.md`) is being built from `docs/PLAN_HARNESS.md`. Done so far:

- Phase 1, the backend for long runs: `fail_claim` replaces `release_claim` and counts failures (back to `waiting` after the first, `needs_handler` after the second); `start_claim`, decisions and payments are safe when tried at the same moment; SQLite runs in WAL mode; runs of the queue agent with their to-do lists (`start_run`, `get_latest_run`, `update_todos`, `finish_run`), and runs left going are marked failed on startup; the instructions are in `backend/instructions/queue.md` and `claim.md`, and the Instructions page shows both
- Phase 2, the document index and the claim file: `backend/documents.py` splits the wording and the manual into 49 sections and notes (`W5`, `M7.4` and so on); `get_claim_file` returns the claim, policy, history, worked-out facts (days to file, earlier claims in 12 months) and the contents with the sections the claim likely needs marked; `read_sections` returns sections and records the read, and `get_claim` lists them in `sections_read`. `docs/SPEC.md` now includes the manual
- Phase 3, the claim agent: `agent/claim_agent.py` works one claim from its claim file with three tools (`read_sections`, `record_decision`, `pay_claim`) and LangChain middleware (model retry, tool retry, a 12-call limit); tool calls run in the order asked; a failure is recorded with `fail_claim`; it reports a one-line outcome with its model calls and tokens, also recorded as a `usage` step. The default model is `deepseek/deepseek-v4.1-flash`. `uv run -m agent CLM-1001` on the live model: approve $420.00, paid, reading only the nine suggested sections, in 3 model calls, 12,895 tokens and 12 seconds
- Phase 4, the queue agent: `agent/queue_agent.py` runs one run of the queue with three tools (`list_waiting_claims`, `write_todos`, `work_claims`); `work_claims` enforces the cap, runs up to five claim agents at once and ticks the to-do list; the missed-claims check sends the agent back (twice at most) when it tries to finish with claims it should still work; the summary is saved with the run. `POST /api/runs/queue` (`run_queue`) starts it in the backend. `uv run -m agent`, `uv run -m agent --cap 5` and `uv run -m agent CLM-1001`
- Phase 5, the dashboard: the queue page has an Agent run panel with a Run the queue button and a cap field, the run's state, its to-do list (To do, In progress, Done, Left for a handler) and its summary; a fifth state, Left for a handler, in Raspberry; the claim page shows What the agent read on its latest run, the failure count and the usage step; the Instructions page shows both sets of instructions

## What's built

- `backend/`: FastAPI on SQLite. The database is `backend/undercover.db`, or the file in `UNDERCOVER_DB`. On startup the backend creates its tables, seeds them from `data/` if the database is empty, and returns any claim left in progress to the queue. It never loads `data/evals/`, `data/security/`, the claims manual or `data/knowledge.json`.
  - Records: `list_claims`, `get_claim`, `get_policy` (with the plan's limits, deductible and add-ons), `get_customer`, `get_claim_history`, `get_policy_wording`, `list_handlers` and `health`
  - Workflow: `run_agent`, `start_claim`, `release_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off` and `get_instructions`
  - Claim states: `waiting`, `in_progress`, `awaiting_signoff` and `decided`. An approve over $1,000.00 is held at `awaiting_signoff`, and `pay_claim` refuses it until a handler signs off; the sign-off releases the payment. A decision is checked: one per claim, only while in progress, and an approve pays more than $0.00 and no more than was claimed
  - The agent's instructions are in `backend/instructions.md`
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter. `run(claim_id, thread_id)` starts the claim, fetches its instructions from the backend and works the claim with six tools that call the API: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, and `record_decision` and `pay_claim`, which are bound to the run's claim. It records each step with the backend. If a run fails or ends without a decision, the claim goes back to `waiting`
- `dashboard/`: React, Vite and TypeScript in the UnderCover brand, with light and dark modes
  - Queue (`#/`): a count of claims in each state and a table of the claims with their decisions, refreshed every three seconds
  - Claim (`#/claims/CLM-1001`): the claim in full, its policy and the customer's earlier claims; the decision with its payout, calculation, reason, policy section and payment status; a Run agent button on a waiting claim; the agent's steps on its latest run, refreshed every second; and, for a payout over $1,000.00, a sign-off where a handler picks their name
  - Agent instructions (`#/instructions`): the agent's instructions, read only
- `e2e/`: Playwright tests of the queue, a decline, the sign-off of a held payout and the instructions. They run their own backend (port 8100) and dashboard (port 5180) on a fresh database in the system's temp folder, so they never touch the development data

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173
- In the dashboard, open a claim and press Run agent. Or, with the backend running, from the command line:
  - `uv run -m agent` decides every waiting claim in the queue, one at a time, printing each decision. A claim that fails is reported and the queue carries on
  - `uv run -m agent CLM-1001` decides one claim
- The agent uses `openai/gpt-6-luna`, or the model in `MODEL_NAME`, such as `openrouter/free`
- `uv run -m backend.seed` resets the database to the seed data
- `npm run check` runs every check
