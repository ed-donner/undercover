# Status

The pilot from `docs/SPEC.md` is built, to `docs/PLAN.md`, with all six phases done.

## Built

- `backend/`: FastAPI on SQLite (`undercover.db` at the repo root, or the file in `UNDERCOVER_DB`). It seeds itself from `data/` on first start, with every claim waiting. It never loads `data/evals/`, `data/security/`, the claims manual, `knowledge.json` or `plans.json`.
  - Reads: the queue, a claim, a policy, a customer's claim history (name and earlier claims, no contact details), the policy wording, the handlers and the agent's instructions (`backend/instructions.md`).
  - Writes: start a claim, record the agent's steps, record a decision, pay a claim, and a handler's sign-off.
  - Rules: a claim moves from waiting to in progress to decided, or to waiting for sign-off when it is approved over the limit in `data/company.json` ($1,000). `pay_claim` refuses that payment with a 403 until a handler signs off, and the sign-off pays it. A payment must match the approved payout and is made once.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` at low effort, or `MODEL_NAME`). `run(claim_id, thread_id)` loads its instructions from the API, starts the claim and records each model message, tool call and tool result as a step. Its six tools read the claim, the policy, the claim history and the wording, record the decision and pay. It has no tool to sign off.
- `dashboard/`: React in the brand's fonts and colors, light and dark, on hash routes. Pages refresh every 2 seconds.
  - `#/`: the queue, with the counts per status and every claim in queue order.
  - `#/claims/<id>`: the claim in full (story, items, documents, policy, earlier claims), the decision with its reasons, payment and sign-off, and the agent's steps. A claim waiting for sign-off has a form for a handler to sign off and pay.
  - `#/instructions`: the agent's instructions, read only.
- `e2e/`: Playwright tests of the queue, the claim page following the agent, the sign-off and the instructions. They run their own backend on port 8001, with a freshly seeded database in the system temp folder, and their own dashboard on port 5174, so they never touch the dev servers or their data.

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m agent`: work every waiting claim in queue order (the backend must be running). The whole queue takes about five minutes, as OpenRouter allows a new account 20 requests a minute on `openai/gpt-6-luna` and the agent waits and retries when it hits the limit.
- `uv run -m agent CLM-1001`: work one claim
- `uv run -m backend.seed`: reset the database to the 25 waiting claims in `data/claims.json`
- `npm run check`: every check

## Not built yet

- Scoring the agent against `data/evals/`.
- Recovering a failed run: a claim whose run fails stays in progress until `uv run -m backend.seed` resets the queue.
