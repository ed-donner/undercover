# Status

The pilot is built, from `docs/PLAN.md`: all six phases are done.

## Built

- `backend/`: FastAPI on SQLite. The database is `backend/undercover.db` (or the file in `UNDERCOVER_DB`), seeded from `data/`, and the backend seeds it on startup if it's missing. It never loads `data/evals/` or `data/security/`.
  - Read operations: the claims queue, a claim, a policy, a customer's claim history (without contact details), the policy wording, the handlers and the agent's instructions.
  - Operations that change a claim: start it, record a decision, pay it and sign it off, plus the agent's steps on each claim.
  - The claim rules are in `backend/store.py`. One function makes every payment. It refuses (403) a payout over $1,000 until a handler signs off, and any amount other than the approved payout.
  - A test checks that every operation has an `operation_id`, a one-line description and no optional inputs.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` at low effort, or `MODEL_NAME`).
  - `run(claim_id, thread_id)` starts the claim, takes its instructions from the backend and posts each step of its work to the backend for the dashboard.
  - The instructions are `backend/instructions.md`, served by `GET /api/instructions`. They draw on the policy wording alone.
  - Its six tools in `agent/tools.py` each make one call to the API: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. A refusal from the backend, such as a blocked payment, comes back to the model as text.
  - If a run fails, it records an error step and the claim stays in progress, so `uv run -m agent CLM-1001` can run it again.
- `dashboard/`: React and Vite in UnderCover's brand, with light and dark mode. Pages poll the API every 2 seconds.
  - The queue (`/`): every claim in queue order with its status, decision and payout, and the counts by status.
  - A claim (`/claims/CLM-1001`): the claim in full, its policy and claim history, the agent's decision with its reason and policy section, the payment, and the agent's steps as they happen. A claim waiting for sign-off shows that its payment is blocked, with a form for a handler to sign off and pay.
  - The agent's instructions (`/instructions`), read only.
- `e2e/`: Playwright tests of the queue, the instructions, the claim page (with live steps and a sign-off) and a handler's whole journey. They run on servers of their own (backend on port 8001 with a freshly seeded `e2e/undercover-e2e.db`, dashboard on port 5174), so they never touch the dev data and can run while `npm run dev` is up.

## Commands

- `npm run dev`: starts the backend (port 8000) and the dashboard (http://localhost:5173)
- `uv run -m backend.seed`: rebuilds the database from `data/`, with every claim waiting
- `uv run -m agent`: works every waiting claim in queue order (the backend must be running)
- `uv run -m agent CLM-1001`: works one claim, waiting or in progress
- `npm run check`: runs every check
