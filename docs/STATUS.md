# Status

The claims pilot from `docs/SPEC.md` is built, to the plan in `docs/PLAN.md`. All six phases are done.

## Built

- `backend/`: FastAPI on SQLite (`backend/undercover.db`, not in git). On first start it creates the database and seeds it from `data/`. It never reads `data/evals/` or `data/security/`, and a test checks this.
  - The read API covers the queue, claims, policies with their plan limits, customers' claim history (without contact details), the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers.
  - The write API covers starting a claim, logging the agent's steps, recording a decision (approve, decline or refer, with the payout, reason and policy section), paying, and a handler's sign-off.
  - Claim states: `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. A referral is a decided claim with the outcome refer. An approval stays in progress until it's paid.
  - The $1,000 rule: a payment over `payout_approval_limit` is refused (403) until a handler signs off, and signing off pays it. Payments must match the approved payout and happen once.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` at low reasoning effort, or `MODEL_NAME`), with up to 10 retries to wait out rate limits. The entry point is `run(claim_id, thread_id)`. It reads its instructions from the API, starts the claim, and logs each tool call, tool result and reply to the backend as it works. It has six tools, each one API call: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim` and `pay_claim`. There is no sign-off tool. Every tool passes the backend's refusals back to the model.
- `dashboard/`: React with React Router, in the UnderCover brand, in light and dark mode.
  - The queue (`/`) shows a count for each state and every claim in order, and refreshes every 3 seconds.
  - The claim page (`/claims/CLM-1001`) shows the claim with its story, items and documents; the agent's decision, reason, policy section and payment; the policy; the claim history; and the agent's steps, refreshed every 2 seconds. On a claim waiting for sign-off, a handler picks their name and signs off and pays.
  - The instructions page (`/instructions`) shows the agent's instructions, read only.
- `e2e/`: Playwright tests of the queue, the claim page, live steps, the sign-off flow and the instructions page. `npm run e2e` starts its own backend on port 8001, with a fresh database at `e2e/undercover-e2e.db`, and its own dashboard on port 5174. It never touches the database `npm run dev` uses.

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m agent`: work every waiting claim, in queue order. It needs `npm run dev` running and `OPENROUTER_API_KEY` in `.env`.
- `uv run -m agent CLM-1001`: work one claim. This also restarts a claim left in progress by a run that stopped partway.
- `uv run -m backend.seed`: reset the database to the seed data
- `npm run check`: run every check

## Not built yet

As `docs/SPEC.md` says: the claims manual, sign-in, real payments and messages to customers. Scoring the agent against `data/evals/` comes later in the course.
