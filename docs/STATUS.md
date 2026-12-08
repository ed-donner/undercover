# Status

The claims pilot, built in phases from `docs/PLAN.md`. The agent's harness (`docs/HARNESS.md`) is being built from `docs/PLAN_HARNESS.md`: phases 1 and 2 of 6 are done.

## Built

- `backend/`: FastAPI and SQLite. The database (`UNDERCOVER_DB`, default `backend/undercover.db`) is seeded from `data/` on first start. Read routes for the queue, claims, policies, customers, the policy wording, the handlers and the agent's instructions (`backend/instructions/`: `queue.md` for running the queue, `claim.md` for working a claim). The policy wording and the claims manual can be read one numbered section at a time. Workflow routes to start a claim, record the agent's steps, record a decision, pay and sign off. Every claim is started as part of a run, which has a cap on the number of claims, a to-do list and a closing summary. A failed try puts a claim back in the queue; a second failure refers it to a handler. Steps from every try stay on the claim. A payout over $1,000 cannot be paid until a handler signs off.
- `agent/`: the UnderCover Agent, `run(claim_id, thread_id)`, on LangChain's `create_agent`. It reads its instructions and the claim, policy, customer and wording through the API, records its decision and pays approved claims. Each step it takes is posted to the backend.
- `dashboard/`: React and Vite in the UnderCover brand, light and dark. The queue, with each claim's state and counts by state; each claim in full with the agent's decision, reasons and steps as it works, and sign-off for payouts over $1,000; and the agent's instructions for running the queue and for working a claim, read only. Pages refresh every two seconds.
- `e2e/`: Playwright tests of the queue, a claim, the instructions, a decision and the sign-off flow. They run their own backend on port 8001 and dashboard on port 5174, on a freshly seeded `e2e/e2e.db`, so they never touch the dev database or call a model.

## Commands

- `npm run dev`: start the backend on port 8000 and the dashboard on port 5173
- `uv run -m backend.seed`: reset the database to the records in `data/`, recreating its tables (run it after pulling a change to the tables)
- `uv run -m agent`: work every waiting claim in queue order (needs the backend running)
- `uv run -m agent CLM-1001`: work one claim
- `npm run check`: every check, including the end-to-end tests

The agent uses `openai/gpt-6-luna` on OpenRouter, or the model in `MODEL_NAME`, such as `openrouter/free`.
