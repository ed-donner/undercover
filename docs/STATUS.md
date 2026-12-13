# Status

The pilot and the harness (`docs/PLAN_HARNESS.md`) are built: a backend, a dashboard for the handlers, and the UnderCover Agent, which runs the whole queue in one run and hands each claim to a fresh claim agent.

## What is built

- `backend/`: FastAPI and SQLite (`main.py` the routes, `models.py` the request bodies, `documents.py` the document sections, `db.py` storage), seeded from `data/` on first start (never `data/evals/` or `data/security/`). Every operation has an `operation_id`, a one-line docstring and no optional inputs.
  - Reads: claims, policies, customers, plans, handlers, settings, the sections of the policy wording and the claims manual (listed, then one at a time), the latest run, and the agent's instructions (`backend/instructions/queue.md` and `claim.md`).
  - Writes: start a claim, record a decision, record a step, release a claim that failed, sign off, pay.
  - Runs: start a run with a cap (it first releases any claim an earlier run left in progress), replace its to-do list, finish it with a summary.
  - A claim is `waiting`, `in_progress`, `awaiting_sign_off`, `decided` or `needs_handler`. A referral is `decided` with the outcome refer. A claim that fails in progress is released: back to `waiting` after one failure, `needs_handler` after two, with the reason recorded as a step.
  - A payout over $1,000 cannot be paid until a handler signs off. `pay_claim` returns 409 until then, whoever calls it. The payment must equal the payout and happens once, and a claim is decided once. No real money moves: a payment is a row in the database.
  - The database is `backend/undercover.db`, or the file named in `UNDERCOVER_DB`.
- `agent/`: the UnderCover Agent, two LangChain `create_agent` agents on OpenRouter (`deepseek/deepseek-v4.1-flash` at low effort, or `MODEL_NAME`).
  - `api.py`: every call to the backend, with the base URL in one place. Backend errors are `ApiError`.
  - `tools.py`: every tool. The claim agent reads the claim, policy, plan and customer, lists and reads sections of the wording and the manual, records its decision and pays. The queue agent lists waiting claims, writes its to-do list and hands each claim to `work_claim`. The run's state reaches the tools through `context_schema` and `ToolRuntime`.
  - `harness.py`: the model, the middleware and the agents. Middleware retries failed model calls twice with backoff, stops a claim agent after 30 model calls, returns backend errors to the model, records each tool call and each section read on the claim, and sends the queue agent back to any claim still waiting within the run (at most twice). `run_claim(claim_id, thread_id)` runs a fresh claim agent; a claim that fails before its decision is released. `run_queue(cap)` runs the queue agent and finishes the run with its summary.
  - `claims.py`: UnderCover's rules for the line a claim agent reports and for the claims a run still owes.
  - The instructions (`backend/instructions/`) give each agent a goal and the rules it must keep, not a script.
- `dashboard/`: the queue with the current run's to-do list and summary, the claim page (decision, reasons, sections read, live steps, documents, policy, customer history, sign-off and pay) and the read-only instructions page for running the queue and working a claim, in light and dark mode. Pages use the address hash: `#/`, `#/claims/CLM-1001`, `#/instructions`.
- `e2e/`: Playwright tests on their own backend (port 8100) and database, so `npm run dev` data is untouched.

## Run

- `npm run dev`: backend on port 8001, dashboard on port 5173
- `npm run reseed`: delete the database and seed it again (needed after a schema change, and before a live trial)
- `uv run -m agent`: one run works every waiting claim, in the order the agent chooses, and ends with a summary (backend running, `OPENROUTER_API_KEY` in `.env`)
- `uv run -m agent --max 5`: the same, capped at five claims; the rest stay waiting
- `uv run -m agent CLM-1001`: the claim agent works one claim, and tries once more if it fails
- `npm run check`: every check

## Known limits

- Claims are worked one at a time.
- Working one named claim makes no to-do list, so the queue page keeps showing the last run.
- The agent has not been scored against the handlers' decisions in `data/evals/`.
- Not built, as the spec says: sign-in, real payments, messages to customers.
