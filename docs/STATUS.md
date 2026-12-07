# Status

The pilot is being built from `docs/PLAN.md`. Phases 1 to 5 of 6 are done.

## Built so far

- `backend/`: FastAPI on SQLite. The database is `backend/undercover.db` (or the file in `UNDERCOVER_DB`), seeded from `data/`, and the backend seeds it on startup if it's missing. Read operations: the claims queue, a claim, a policy, a customer's claim history (without contact details), the policy wording and the handlers. Operations that change a claim: start it, record a decision, pay it and sign it off, plus the agent's steps on each claim. The claim rules are in `backend/store.py`: an approval over $1,000 waits for a handler's sign-off, and `pay` refuses its payment (403) until then.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` at low effort, or `MODEL_NAME`). `run(claim_id, thread_id)` starts the claim, takes its instructions from the backend (`backend/instructions.md`, served by `GET /api/instructions`) and posts each step of its work to the backend. Its six tools in `agent/tools.py` each make one call to the API: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. A refusal from the backend, such as a blocked payment, comes back to the model as text. If a run fails, it records an error step and the claim stays in progress, so it can be run again.
- `dashboard/`: React and Vite in UnderCover's brand, with light and dark mode. The queue (`/`) shows every claim in queue order with counts by status, and the agent's instructions (`/instructions`) are read only. Pages poll the API every 2 seconds. A claim's page (`/claims/CLM-1001`) shows the claim in full, its policy and claim history, the agent's decision with its reason and policy section, the payment, and the agent's steps as they happen. A claim waiting for sign-off shows that its payment is blocked, with a form for a handler to sign off and pay.
- `e2e/`: Playwright tests of the queue, the instructions and the claim page, including live steps and a sign-off. They run on servers of their own (backend on port 8001 with a freshly seeded `e2e/undercover-e2e.db`, dashboard on port 5174), so they never touch the dev data and can run while `npm run dev` is up.

## Commands

- `npm run dev`: starts the backend (port 8000) and the dashboard (http://localhost:5173)
- `uv run -m backend.seed`: rebuilds the database from `data/`, with every claim waiting
- `uv run -m agent`: works every waiting claim in queue order (the backend must be running)
- `uv run -m agent CLM-1001`: works one claim, waiting or in progress
- `npm run check`: runs every check
