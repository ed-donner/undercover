# Plan: the agent's harness

Builds what `docs/HARNESS.md` asks for, on top of the pilot in `docs/STATUS.md`. It follows `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`. `docs/PLAN.md` stays as the pilot's finished plan.

## Decisions that shape the plan

- **Two agents, both our own `create_agent`.** A *queue agent* runs the whole queue and a *claim agent* works one claim. The claim agent is today's agent with new tools. The queue agent hands each claim to it through a `work_claim` tool. No new framework: `deepagents` is in `pyproject.toml` but the brief asks us to build these pieces ourselves, so we use only `create_agent` and LangChain's own middleware.
- **A fresh claim agent per claim.** `work_claim(claim_id)` builds a new claim agent on a new thread, runs it, and returns one line made from the backend's record of the claim, such as `CLM-1001: approve $420.00 (decided)` or `CLM-1004: failed (timeout), back in the queue`. The line comes from the backend, not from the model's reply, so it is always accurate. The queue agent's context grows by one line per claim, not by a whole claim's work.
- **The to-do list is our own tool, stored in the backend.** The queue agent has a `write_todos` tool that replaces the whole list each call (items with a status of `to_do`, `in_progress`, `done` or `left_for_handler`) and posts it to the backend. LangChain's `TodoListMiddleware` keeps its list inside the agent's state, where the dashboard cannot see it, so a small tool of our own is simpler than syncing that state out.
- **Runs are a backend record.** A new `runs` table holds each run: its cap, the to-do list, when it started, and the final summary. The queue page shows the latest run.
- **The cap is enforced in code.** `work_claim` counts the distinct claims it has started in this run and refuses a new one once the cap is reached. A retry of a claim already started does not count again. The full queue is a run whose cap is the number of waiting claims, so the API keeps no optional inputs.
- **Failure handling in three layers.**
  1. `ModelRetryMiddleware` on both agents retries provider errors and timeouts with backoff. The model client gets a timeout so a hung call becomes an error.
  2. `ModelCallLimitMiddleware` on the claim agent stops a claim that loops.
  3. `work_claim` catches anything that escapes and, if the claim is still `in_progress`, calls a new backend operation, `release_claim`. That adds one to the claim's attempts: after the first failure the claim goes back to `waiting`, after the second it goes to a new state, `needs_handler`. A claim agent that finishes without deciding counts as a failure too.
- **No claim decided or paid twice: the backend already guarantees it.** `record_decision` needs `in_progress`, `start_claim` needs `waiting` and `pay_claim` pays once. `release_claim` only acts on an `in_progress` claim, so a claim that failed after its decision is never put back. Tests cover each of these against the new flow.
- **A new claim state, `needs_handler`.** The spec's four states have no place for a claim the agent gave up on, and calling it `decided` would hide it. The dashboard shows it as "Needs a handler" in Raspberry, the fifth brand color.
- **Stuck claims from crashed runs.** Starting a run releases any claim left `in_progress` by an earlier run, as a failed attempt. This fixes the pilot's known limit.
- **The check for missed claims runs in code after the queue agent finishes.** The instructions tell the queue agent to check the waiting claims before it writes its summary. The harness then checks too: if a claim this run started is back in `waiting`, or the run is under its cap while claims are still waiting, it tells the queue agent which ones and lets it carry on, at most twice. Only then is the run finished. The code check is there because a model can stop early, and the brief asks for a guarantee.
- **Documents by section.** The backend splits `policy_wording.md` and `claims_manual.md` at their `##` headings. New operations list a document's sections and return one section. The claim agent gets `list_sections(document)` and `read_section(document, section)` in place of `get_policy_wording`, and the whole-wording endpoint goes. Each `read_section` call is posted as a step of a new kind, `read`, with readable text such as "Claims manual, 9. Repeat claims", and the claim page lists these under "Sections read".
- **Two sets of instructions.** `backend/instructions/queue.md` and `backend/instructions/claim.md`, served together by `get_instructions` as `{queue, claim}` and shown on the instructions page under two headings. Written from the policy wording and the claims manual only. `data/evals/` is not opened.
- **The model.** `deepseek/deepseek-v4.1-flash` at low reasoning effort by default. `MODEL_NAME` still overrides it, as now.
- **Command line.** `uv run -m agent` runs the whole queue, `uv run -m agent --max 5` caps it at five claims, `uv run -m agent CLM-1001` works one named claim through `work_claim` directly (with the same retry and release), without a queue agent. `run(claim_id, thread_id, llm)` stays the claim agent's one entry point, as `docs/TECH_STACK.md` says; `run_queue(cap, llm, claim_llm)` is the new entry point for a run.
- **Reseeding.** The schema changes (attempts, runs), and `CREATE TABLE IF NOT EXISTS` does not add columns, so an old database must be rebuilt. `uv run -m backend.reseed` deletes and reseeds the database named by `UNDERCOVER_DB`, and `npm run reseed` runs it.
- **Tests never call a model.** Both agents run on the stub model already in `agent/tests/test_agent.py`. Failures are injected with a stub that raises, so retries, releases and the cap are tested without a network.

## Phase 1: Backend for runs, retries and sections

The backend pieces the harness needs, before any agent changes.

Build:
- Schema: `attempts INTEGER NOT NULL DEFAULT 0` on `claims`; a `runs` table (`run_id`, `started_at`, `cap`, `todos` as JSON, `summary`).
- `release_claim` (claim id, reason): only from `in_progress`; adds an attempt; back to `waiting` after one failure, `needs_handler` after two; records a step with the reason.
- `start_run` (cap): creates a run and releases claims left `in_progress`. `update_todos` (run id, items). `finish_run` (run id, summary). `get_latest_run`: the latest run with its to-do list and summary, or 404 when there is none.
- `list_sections` (document) and `get_section` (document, section number) for `policy-wording` and `claims-manual`. Remove `get_policy_wording`, and swap the agent's wording tool for `list_sections` and `read_section` in the same commit so every commit stays green.
- Step kinds `tool`, `read`, `reply` and `error` (a release records why the attempt failed).
- `backend/instructions/` with `queue.md` and `claim.md` (first versions; the claim instructions are finished in phase 2). `get_instructions` returns both.
- `backend/reseed.py` and `npm run reseed`.

Success criteria:
- [x] Tests: a release from `in_progress` goes to `waiting` with one attempt; a second release goes to `needs_handler`; a release of a `waiting`, `decided` or `awaiting_sign_off` claim returns 409 and changes nothing.
- [x] Test: a claim released to `waiting` can be started and decided again, and is paid at most once.
- [x] Test: `start_run` puts a claim stuck `in_progress` back to `waiting` with one attempt.
- [x] Tests: `update_todos` replaces the list; `get_latest_run` returns the newest run; an unknown status in a to-do item returns 422.
- [x] Tests: the manual lists 14 sections and the wording 12; `get_section` returns section 9 of the manual with its heading; an unknown document or section returns 404.
- [x] `curl localhost:8001/openapi.json` shows an `operationId` and a summary on every operation, and no optional parameters.
- [x] `npm run reseed` rebuilds the database and `curl localhost:8001/api/claims` shows 25 waiting claims.
- [x] `uv run ruff check`, `uv run ruff format --check`, `pyright` and `uv run pytest` pass with coverage at least 80%.

## Phase 2: The claim agent reads the manual

Turns the pilot's agent into the claim agent: section lookups, the new model, retries and a call limit.

Build:
- Tools `list_sections` and `read_section`; `get_policy_wording` removed. `StepRecorder` posts `read_section` calls as `read` steps with the document name and section heading.
- `DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"`, low reasoning effort, a timeout on the client.
- `ModelRetryMiddleware` and `ModelCallLimitMiddleware` on the claim agent.
- `backend/instructions/claim.md` rewritten from the policy wording and the claims manual: the manual's order of work (section 4), required documents (5), payout (6), interpretation notes (7), disagreements (8), repeat claims (9) and meals without receipts (10), each as a pointer to look the section up, not a copy of it.
- `docs/SPEC.md`: the claims manual moves out of "Not for now"; decisions follow the policy wording and the manual, with the wording first.

Success criteria:
- [x] Test with a stub model: a scripted claim run that calls `list_sections` and `read_section` records `read` steps such as "Claims manual, 9. Repeat claims" and ends `decided`.
- [x] Test: no agent tool returns a whole document (the tools list has no `get_policy_wording`).
- [x] Test: `model()` picks `deepseek/deepseek-v4.1-flash` at low effort by default and `MODEL_NAME` when set.
- [x] Test: a stub model that fails once with a timeout and then succeeds still decides the claim.
- [x] Test: tools use only `/api/` routes and no agent module opens files under `data/`.
- [x] `grep -rn "evals" backend/instructions agent` finds nothing but the test that guards against it.
- [x] Python checks pass with coverage at least 80%.

## Phase 3: The queue agent

One run works the queue: to-do list, a claim agent per claim, the cap, failures and the check for missed claims.

Build:
- `agent/queue.py`: tools `list_waiting_claims`, `write_todos` and `work_claim`, built for one run so they know its id and cap. `work_claim` runs the claim agent on a new thread, releases the claim on failure and returns one line.
- `run_queue(cap, llm, claim_llm)`: starts the run, runs the queue agent with `ModelRetryMiddleware`, runs the check for missed claims (at most two more rounds), finishes the run with the summary and returns it.
- `backend/instructions/queue.md`: plan the to-do list from the waiting claims, choose the order, keep the list current, hand each claim to `work_claim`, retry a claim that came back, mark one left for a handler, check for waiting claims, then write a short summary for the handlers.
- `agent/__main__.py`: `uv run -m agent`, `uv run -m agent --max 5`, `uv run -m agent CLM-1001`. Prints one line per claim and the summary.

Success criteria (all on stub models):
- [x] Test: a run stores the to-do list and its updates, and `get_latest_run` shows every item `done` and the summary at the end.
- [x] Test: a run with cap 2 decides two claims and leaves 23 waiting; a third `work_claim` call returns that the cap is reached and starts nothing.
- [x] Test: a claim agent that raises does not stop the run: the next claim is still decided.
- [x] Test: a claim that fails once goes back to `waiting`, is worked again in the same run and ends decided.
- [x] Test: a claim that fails twice ends `needs_handler` and the run carries on.
- [x] Test: a claim agent that ends without a decision is released like a failure.
- [x] Test: a queue agent that stops before its cap is told which claims are still waiting, works them, and the run finishes with none missed.
- [x] Test: calling `work_claim` on a decided claim does not decide or pay it again.
- [x] Test: the CLI with `--max 5` runs a capped run; with an id it works that one claim; with neither it caps at the number of waiting claims.
- [x] Python checks pass with coverage at least 80%.

## Phase 4: Dashboard

Shows the run, what the agent read, the new state and both sets of instructions.

Build:
- Queue page: a "Current run" panel above the table, from `get_latest_run`, with each to-do item and its status ("To do", "In progress", "Done", "Left for a handler"), the cap, and the summary once the run is finished. It refreshes with the queue.
- Claim page: "Sections read", the `read` steps in order. The step list shows `read` steps with the rest.
- `needs_handler` in the state pill and types, shown as "Needs a handler" in Raspberry.
- Instructions page: "Running the queue" and "Working a claim", read only.
- Types in `dashboard/src/api.ts` for runs and to-do items.

Success criteria:
- [x] `npm run check:ts` passes: Prettier, ESLint, `tsc`, and vitest with coverage at least 80%.
- [x] Tests: the run panel renders each to-do status and the summary; it is hidden when there is no run; the claim page lists sections read; the pill shows "Needs a handler"; the instructions page shows both headings.
- [x] Checked in the browser with Playwright (the MCP server is not connected in this session, so a Playwright script took the screenshots) on `npm run dev`, with a run seeded through the API: the run panel, the sections read and the new pill look right in light and dark mode (screenshots taken).
- [x] No borders on one edge, no thin lines across the top, no gradient fills, no exclamation marks, no emojis.

## Phase 5: End-to-end, the live run and the docs

Locks the flow in with Playwright, runs it once for real and brings the docs up to date.

Build:
- Playwright tests, seeded through the API with no model: the run panel shows a to-do list and its summary; a claim shows its sections read; a claim at `needs_handler` shows the pill.
- `docs/SPEC.md`, `docs/TECH_STACK.md` (model, the two agents, middleware, run entry points) and `docs/STATUS.md` (what is built, `npm run reseed`, `uv run -m agent --max 5`, the new known limits).
- Refresh `AGENTS.md` with the `agents-md-from-codebase` skill only if the build changed what it says. It did not: `AGENTS.md` points to `docs/STATUS.md` for the commands, and the two it names still work, so it is left as it is.

Success criteria:
- [x] `npm run e2e` passes and leaves `backend/undercover.db` untouched.
- [x] Live run, the only check that calls a model: `npm run reseed`, `npm run dev`, then `uv run -m agent --max 5` on the default model works five claims on its own and prints a summary. `curl /api/claims` shows five claims decided or awaiting sign-off and 20 waiting. (Done: CLM-1001 to CLM-1005, four decided and CLM-1003 awaiting sign-off at $3,750, every to-do item done.)
- [x] Checked in the browser during that run: the run panel fills in and ticks off its to-do items, and each worked claim shows its steps and the sections it read (screenshots taken).
- [x] `npm run check` passes: ruff, pyright, pytest at 80%, ESLint, Prettier, tsc, vitest at 80%, Playwright.
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is.
- [x] `git status` is clean, each phase is its own commit, and the pre-commit hook ran every time.

## Out of scope

Running claims in parallel, scoring the agent against `data/evals/`, sign-in, real payments and messages to customers. Nothing here is built ahead for durable state or the swarm.

## Open points for your review

- **A new claim state, `needs_handler`.** The brief says a claim that fails twice is "left for a handler", and none of the four states fits. Say if you would rather it show as `decided` with the outcome refer.
- **Retries count claims, not attempts, against the cap.** A capped run of five works five distinct claims, even if one of them needs a second try.
- **One named claim skips the queue agent.** `uv run -m agent CLM-1001` goes straight to the claim agent, with the same retry and release, so it makes no to-do list and the run panel keeps the last run.
- **The check for missed claims is in code as well as in the instructions.** It gives the queue agent at most two more rounds before the run is finished.
- **The skills line in `docs/PROCESS.md`.** `github-story-to-merge` works through GitHub issues and pull requests, which conflicts with "Never push", so as in the pilot this plan uses only local commits.
