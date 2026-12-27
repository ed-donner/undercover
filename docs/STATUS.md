# Status

The pilot from `docs/SPEC.md` is built, to `docs/PLAN.md`, with all six phases done. The harness from `docs/HARNESS.md` is built, to `docs/PLAN_HARNESS.md`, with all five phases done.

After the harness, a code review found the agent's code badly organized and its instructions written as scripts. The agent was restructured into the four modules below, the backend into a router for each part of its API, and the instructions rewritten as goals. `docs/CODE_STANDARDS.md` and `docs/PROCESS.md` now hold the rules and the review step that keep it that way.

The database's tables changed with the harness, so run `uv run -m backend.seed` once after pulling.

## Built

- `backend/`: FastAPI on SQLite (`undercover.db` at the repo root, or the file in `UNDERCOVER_DB`). It seeds itself from `data/` on first start, with every claim waiting. It never loads `data/evals/`, `data/security/`, `knowledge.json` or `plans.json`.
  - Code: `main.py` builds the app, with health and the instructions, and adds the `/api` prefix once over four routers: `claims.py` (the queue and each claim's way to a decision and payment), `records.py` (policies, claim histories and handlers), `documents.py` (the wording and the manual) and `runs.py`. `db.py` holds the database, `data.py` the records in `data/` (with `company.json` read once), `seed.py` the reseed and `models.py` the API's shapes.
  - Reads: the queue, a claim, a policy, a customer's claim history (name and earlier claims, no contact details), the handlers, the agent's instructions (`backend/instructions/queue.md` for running the queue and `backend/instructions/claim.md` for working a claim) and the contents of the policy wording and the claims manual (`GET /api/documents/{policy_wording|claims_manual}`, each section with its topics).
  - Writes: start a claim, record the agent's steps, read a section of the wording or the manual for a claim (recorded on the claim as a read), release a claim that failed, record a decision, pay a claim, and a handler's sign-off.
  - Runs (`backend/runs.py`): start a run with its cap, get the current run (the latest, or null), replace its to-do list (each item to do, in progress, done or left for a handler) and finish it with a summary. A finished run can't change. A reseed clears the runs.
  - Rules: a claim moves from waiting to in progress to decided, or to waiting for sign-off when it is approved over the limit in `data/company.json` ($1,000). `pay_claim` refuses that payment with a 403 until a handler signs off, and the sign-off pays it. A payment must match the approved payout and is made once. `release_claim` puts a claim in progress back to waiting with the reason as an error step, or to left for a handler at its second failure; it refuses a claim that is not in progress, so a decided claim is never decided again.
- `agent/`: the UnderCover Agent, two LangChain `create_agent` agents on OpenRouter (`deepseek/deepseek-v4.1-flash` at low effort with a 120-second timeout, or `MODEL_NAME`), in four modules that depend one way (`__main__` uses `claims`, which uses `harness`, `tools` and `api`):
  - `api.py`: the only code that calls the backend. The base URL is defined once, and each operation is a function named after its operation_id. A refusal raises `ApiError` with the backend's reason.
  - `harness.py`: the generic agent machinery, which knows nothing about claims. It holds the model; middleware that retries a failed model call 3 times and a tool that can't reach the backend 3 times; middleware that gives the model a tool's refusal as the tool's result; `CheckBeforeFinishing`, which runs a check when the agent tries to finish and sends it back with a reminder a limited number of times; and the loop that runs an agent to its answer under a step limit.
  - `tools.py`: every tool, and the two contexts they read through `ToolRuntime`. `ClaimContext` holds the claim a claim agent works, so its tools act only on that claim. `RunContext` holds the run's id and cap, how to work a claim, and the claims started. The claim agent's seven tools read the claim, the policy and the claim history, list the contents of the wording and the manual, read one section at a time (recorded on the claim), record the decision and pay; it has no tool to sign off. The queue agent's three are `list_waiting_claims` (no customer names), `write_todos` (the run's to-do list, kept in the backend) and `work_claim`, which enforces the cap (a retried claim counts once), works one claim at a time behind a lock and returns the claim's one line.
  - `claims.py`: UnderCover's work. `work(claim_id)` starts the claim and runs the claim agent (`run_claim_agent(claim_id, thread_id)`, with the instructions from the API), recording each model message, tool call and tool result as a step; if the run fails or ends without a decision, it releases the claim. A claim stops after 50 steps. `run_queue(max_claims)` starts a run and runs the queue agent, with the check for missed claims (claims to try again, and waiting claims while under the cap) at most twice. A run stops after 500 steps, and the agent's final message is the run's summary.
  - The instructions (`backend/instructions/`) give each agent its goal, its rules and what to report, not steps. On the default model a claim agent reads 8 to 15 sections, about 12 on average.
- `dashboard/`: React in the brand's fonts and colors, light and dark, on hash routes. Pages refresh every 2 seconds. `src/api.ts` is the only code that calls the backend, with `/api` defined once.
  - `#/`: the queue, with the agent's current run (its cap, its to-do list with each item's status, progress, and the summary once it finishes), the counts per status (including left for a handler) and every claim in queue order.
  - `#/claims/<id>`: the claim in full (story, items, documents, policy, earlier claims), the decision with its reasons, payment and sign-off, the sections the agent read, and the agent's steps. A claim waiting for sign-off has a form for a handler to sign off and pay.
  - `#/instructions`: the agent's instructions for running the queue and for working a claim, read only.
- `e2e/`: Playwright tests of the queue, the queue page following the agent's run, the claim page following the agent, what the agent read, a claim left for a handler, the sign-off and the instructions. They run their own backend on port 8001, with a freshly seeded database in the system temp folder, and their own dashboard on port 5174, so they never touch the dev servers or their data.

## Commands

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m agent`: one run over every waiting claim, in the order the agent chooses, ending with a summary (the backend must be running). A claim takes about 15 to 25 seconds on the default model.
- `uv run -m agent --max 5`: a run capped at five claims, with the rest left waiting. It takes about 80 seconds and a few cents on the default model.
- `uv run -m agent CLM-1001`: work one claim. It prints a line such as `CLM-1001  approve  $420.00  decided  paid`, or `CLM-1001  failed: <reason>  waiting` when it fails. A claim that isn't waiting is refused with the backend's reason, such as `CLM-1001 is decided, not waiting`, and an exit status of 1.
- `uv run -m backend.seed`: reset the database to the 25 waiting claims in `data/claims.json`
- `npm run check`: every check

## Not built yet

- Scoring the agent against `data/evals/`.
- A claim stays in progress if a run is stopped by hand with Ctrl-C in the middle of it; `curl -X POST localhost:8000/api/claims/<id>/release -H 'Content-Type: application/json' -d '{"reason": "Stopped by hand"}'` puts it back.
