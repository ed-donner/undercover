# Status

The pilot is built: a backend, a dashboard for the handlers and a first UnderCover Agent. The harness (`docs/PLAN_HARNESS.md`) is being built: phases 1 to 4 are done: the backend for runs, retries and sections, the claim agent reading the manual, the queue agent, and the dashboard.

## What is built

- `backend/`: FastAPI and SQLite, seeded from `data/` on first start (never `data/evals/` or `data/security/`). Every operation has an `operation_id`, a one-line docstring and no optional inputs.
  - Reads: claims, policies, customers, plans, handlers, settings, the sections of the policy wording and the claims manual one at a time, the latest run, and the agent's instructions (`backend/instructions/queue.md` and `claim.md`).
  - Runs: start a run with a cap (it releases claims an earlier run left in progress), replace its to-do list, finish it with a summary.
  - A claim that fails in progress is released: back to `waiting` after one failure, `needs_handler` after two.
  - Writes: start a claim, record a decision, record a step, sign off, pay.
  - A claim is `waiting`, `in_progress`, `awaiting_sign_off` or `decided`. A referral is `decided` with the outcome refer.
  - A payout over $1,000 cannot be paid until a handler signs off. `pay_claim` returns 409 until then, whoever calls it. The payment must equal the payout and happens once. No real money moves: a payment is a row in the database.
  - The database is `backend/undercover.db`, or the file named in `UNDERCOVER_DB`. Delete it to start over.
- `agent/`: the UnderCover Agent, LangChain `create_agent` on OpenRouter (`deepseek/deepseek-v4.1-flash` at low effort, or `MODEL_NAME`). Its tools call the backend API only. Tool errors go back to the model. Each tool call is posted to the claim as a step, and each section it reads as a `read` step. It looks up sections of the policy wording and the claims manual rather than reading them whole. Failed model calls are retried twice with backoff, and a claim is stopped after 30 model calls.
- `dashboard/`: the queue with the current run's to-do list and summary, the claim page (decision, reasons, sections read, live steps, documents, policy, customer history, sign-off and pay) and the read-only instructions page for running the queue and working a claim, in light and dark mode. A claim left for a handler shows as Needs a handler. Pages use the address hash: `#/`, `#/claims/CLM-1001`, `#/instructions`.
- `e2e/`: Playwright tests on their own backend (port 8100) and database, so `npm run dev` data is untouched.

## Run

- `npm run dev`: backend on port 8001, dashboard on port 5173
- `npm run reseed`: delete the database and seed it again (needed after a schema change)
- `uv run -m agent`: one run works every waiting claim, in the order the agent chooses, and ends with a summary (backend running, `OPENROUTER_API_KEY` in `.env`)
- `uv run -m agent --max 5`: the same, capped at five claims; the rest stay waiting
- `uv run -m agent CLM-1001`: the agent works one claim, and tries once more if it fails
- `npm run check`: every check

## Known limits

- The agent has not been scored against the handlers' decisions in `data/evals/`.
- Not built, as the spec says: the claims manual, sign-in, real payments, messages to customers.
