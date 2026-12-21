# Status

The pilot from `docs/SPEC.md`, built to `docs/PLAN.md`. Phases 1 to 4 of 6 are done.

## Built

- `backend/`: FastAPI on SQLite (`undercover.db` at the repo root, or the file in `UNDERCOVER_DB`). It seeds itself from `data/` on first start, with every claim waiting.
  - Reads: the queue, a claim, a policy, a customer's claim history, the policy wording, the handlers and the agent's instructions (`backend/instructions.md`).
  - Writes: start a claim, record the agent's steps, record a decision, pay a claim, and a handler's sign-off.
  - Rules: an approval over the limit in `data/company.json` ($1,000) waits for a handler's sign-off, and `pay_claim` refuses it with a 403 until then. The sign-off pays it.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` at low effort, or `MODEL_NAME`). `run(claim_id, thread_id)` loads its instructions from the API, starts the claim and records each model message, tool call and tool result as a step. Its six tools read the claim, the policy, the claim history and the wording, record the decision and pay.
- `dashboard/`: React in the brand's fonts and colors, light and dark. The queue page shows the counts per status and every claim in queue order, refreshing every 2 seconds. Hash routes: `#/` and `#/claims/<id>` (a placeholder for now).
- `e2e/`: Playwright tests of the queue. They run their own backend on port 8001, with a freshly seeded database in the system temp folder, and their own dashboard on port 5174, so they never touch the dev servers or their data.

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m agent`: work every waiting claim in queue order (the backend must be running)
- `uv run -m agent CLM-1001`: work one claim
- `uv run -m backend.seed`: reset the database to the 25 waiting claims in `data/claims.json`
- `npm run check`: every check
