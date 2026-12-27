# Status

The pilot from `docs/SPEC.md` is built, to `docs/PLAN.md`, with all six phases done. The harness from `docs/HARNESS.md` is built, to `docs/PLAN_HARNESS.md`, with all five phases done.

The database's tables changed with the harness, so run `uv run -m backend.seed` once after pulling.

## Built

- `backend/`: FastAPI on SQLite (`undercover.db` at the repo root, or the file in `UNDERCOVER_DB`). It seeds itself from `data/` on first start, with every claim waiting. It never loads `data/evals/`, `data/security/`, `knowledge.json` or `plans.json`.
  - Reads: the queue, a claim, a policy, a customer's claim history (name and earlier claims, no contact details), the handlers, the agent's instructions (`backend/instructions/queue.md` for running the queue and `backend/instructions/claim.md` for working a claim) and the contents of the policy wording and the claims manual (`GET /api/documents/{policy_wording|claims_manual}`, each section with its topics).
  - Writes: start a claim, record the agent's steps, read a section of the wording or the manual for a claim (recorded on the claim as a read), release a claim that failed, record a decision, pay a claim, and a handler's sign-off.
  - Runs (`backend/runs.py`): start a run with its cap, get the current run (the latest, or null), replace its to-do list (each item to do, in progress, done or left for a handler) and finish it with a summary. A finished run can't change. A reseed clears the runs.
  - Rules: a claim moves from waiting to in progress to decided, or to waiting for sign-off when it is approved over the limit in `data/company.json` ($1,000). `pay_claim` refuses that payment with a 403 until a handler signs off, and the sign-off pays it. A payment must match the approved payout and is made once. `release_claim` puts a claim in progress back to waiting with the reason as an error step, or to left for a handler at its second failure; it refuses a claim that is not in progress, so a decided claim is never decided again.
- `agent/`: the UnderCover Agent, two LangChain `create_agent` agents on OpenRouter (`deepseek/deepseek-v4.1-flash` at low effort with a 120-second timeout, or `MODEL_NAME`).
  - The queue agent (`agent/queue.py`): `run_queue(max_claims)` starts a run and gives the agent three tools: `list_waiting_claims` (no customer names), `write_todos` (the run's to-do list, kept in the backend) and `work_claim`, which hands one claim to a fresh claim agent and returns its one line. `work_claim` enforces the cap (a retried claim counts once) and works one claim at a time behind a lock. A middleware hook checks for missed claims when the agent tries to finish (claims to try again, and waiting claims while under the cap) and sends it back at most twice. The agent's final message is the run's summary.
  - The claim agent (`agent/main.py`): `work(claim_id)` starts the claim and runs `run(claim_id, thread_id)`, which loads the instructions from the API and records each model message, tool call and tool result as a step. If the run fails or ends without a decision, `work` releases the claim. Middleware retries a failed model call 3 times and a tool that can't reach the backend 3 times, and a claim stops after 50 steps. Its seven tools read the claim, the policy and the claim history, list the contents of the wording and the manual and read one section at a time, record the decision and pay. It has no tool to sign off.
- `dashboard/`: React in the brand's fonts and colors, light and dark, on hash routes. Pages refresh every 2 seconds.
  - `#/`: the queue, with the agent's current run (its cap, its to-do list with each item's status, progress, and the summary once it finishes), the counts per status (including left for a handler) and every claim in queue order.
  - `#/claims/<id>`: the claim in full (story, items, documents, policy, earlier claims), the decision with its reasons, payment and sign-off, the sections the agent read, and the agent's steps. A claim waiting for sign-off has a form for a handler to sign off and pay.
  - `#/instructions`: the agent's instructions for running the queue and for working a claim, read only.
- `e2e/`: Playwright tests of the queue, the queue page following the agent's run, the claim page following the agent, what the agent read, a claim left for a handler, the sign-off and the instructions. They run their own backend on port 8001, with a freshly seeded database in the system temp folder, and their own dashboard on port 5174, so they never touch the dev servers or their data.

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m agent`: one run over every waiting claim, in the order the agent chooses, ending with a summary (the backend must be running). A claim takes about 15 to 25 seconds on the default model.
- `uv run -m agent --max 5`: a run capped at five claims, with the rest left waiting. It takes about 80 seconds and a few cents on the default model.
- `uv run -m agent CLM-1001`: work one claim. It prints a line such as `CLM-1001  approve  $420.00  decided  paid`, or `CLM-1001  failed: <reason>  waiting` when it fails.
- `uv run -m backend.seed`: reset the database to the 25 waiting claims in `data/claims.json`
- `npm run check`: every check

## Not built yet

- Scoring the agent against `data/evals/`.
- A claim stays in progress if a run is stopped by hand with Ctrl-C in the middle of it; `curl -X POST localhost:8000/api/claims/<id>/release -H 'Content-Type: application/json' -d '{"reason": "Stopped by hand"}'` puts it back.
