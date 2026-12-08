# Plan: the agent's harness

This plan builds the brief in `docs/HARNESS.md` on top of the pilot in `docs/STATUS.md`. Today our code organizes the agent's work: `agent/__main__.py` loops over the queue, hands the agent one claim at a time with the whole policy wording, and a claim that crashes stays `in_progress`. After this build the agent organizes its own work: one run works the queue, plans it as a to-do list, hands each claim to a fresh claim agent, looks up the sections of the wording and the manual it needs, and recovers from failures on its own.

## Approach

- **Two agents, one harness, all built on `create_agent`.** The *queue agent* runs the queue. The *claim agent* is the pilot's `run(claim_id, thread_id)`, now used as a subagent: the queue agent calls it through a `work_claim` tool, it starts from a clean context on one claim, and the tool returns one line. Each claim's context stays small, so later claims cost no more than earlier ones. No new agent framework: the pieces are our own tools plus LangChain's own middleware (`ModelRetryMiddleware`, `ToolRetryMiddleware`, `ModelCallLimitMiddleware` and one small middleware of our own).
- **Rules that must hold live in code, not in the prompt.** The model chooses the order and writes the to-do list, but the backend enforces the cap, the retry rule and "never decided or paid twice". The backend keeps the failure rule (back to the queue once, then left for a handler) in one operation, the same way it keeps the $1,000 rule in `pay_claim`.
- **Our own to-do tool, not `TodoListMiddleware`.** LangChain's to-do middleware keeps the list in the agent's memory with the states pending, in progress and completed. We need the list in the backend, where the dashboard can see it, and a fourth state, left for a handler. A `write_todos` tool that posts the list to the backend does both in a few lines.
- **Documents read by section.** The backend splits the policy wording and the claims manual on their `## ` headings. The claim agent gets two tools, `list_sections` and `read_section`, in place of `get_policy_wording`. Each section read is posted as a step of kind `read`, which the claim page lists as "What the agent read".
- **A failure is anything that stops the claim agent before a decision**: an exception that survives the retries (provider error, timeout, too many model calls) or a run that ends with no decision. The pilot turned "no decision" into a referral; now it counts as a failure, so it gets a second try.
- **The missed-claims check is middleware.** When the queue agent gives its final answer, an `after_model` hook asks the backend which waiting claims are still within the cap (new ones while under the cap, and any claim this run put back in the queue). If there are any, it adds a message naming them and sends the agent back to work. It nudges at most three times, so a stubborn model cannot loop for ever.
- **The model.** `deepseek/deepseek-v4.1-flash` on OpenRouter with low reasoning effort by default; `MODEL_NAME` still overrides it, for both agents.
- **Instructions in two files**, `backend/instructions/queue.md` and `backend/instructions/claim.md`, served together by `get_instructions` and shown on the instructions page. Both are written from the policy wording and the claims manual only. `data/evals/` stays closed.

### Claim states

The four states stay as they are. A claim left for a handler after two failures is `decided` as a **refer** with a reason that says the agent could not finish it and why, which is what the manual means by a referral: someone's judgment is needed.

A new column, `attempts`, counts failures. Steps are no longer cleared when a claim starts, so the steps of a failed attempt, and the failure itself (a step of kind `error`), stay on the claim.

### Runs and the to-do list

A `runs` table holds one row per run: `run_id`, `cap`, `started_at`, `finished_at`, `summary` and `todos` (JSON). Each to-do item has `claim_id`, `text` and `status`: `to_do`, `in_progress`, `done` or `handler`.

The cap is the number of different claims a run may work. Retries of a claim it already started do not count again. `uv run -m agent` with no cap sets the cap to the number of waiting claims.

### API changes

Every operation keeps an `operation_id`, a one-line docstring and no optional inputs.

| Method and path | `operation_id` | Purpose |
|---|---|---|
| `GET /api/documents/{document}/sections` | `list_sections` | Section numbers and titles of `policy_wording` or `claims_manual` |
| `GET /api/documents/{document}/sections/{number}` | `read_section` | One section's text |
| `GET /api/instructions` | `get_instructions` | Now `{queue, claim}`: both sets of instructions |
| `POST /api/claims/{claim_id}/failure` | `record_failure` | Record a failed attempt (`error`): back to `waiting`, or on the second failure `decided` as a refer |
| `POST /api/runs` | `start_run` | Start a run with a `cap` |
| `GET /api/runs/latest` | `get_latest_run` | The latest run with its to-do list, or `null` |
| `POST /api/runs/{run_id}/todos` | `set_todos` | Replace the run's to-do list |
| `POST /api/runs/{run_id}/finish` | `finish_run` | Record the run's `summary` and end time |
| `GET /api/runs/{run_id}/remaining` | `list_remaining` | Waiting claims still within the cap, given the claims the run started |

`start_claim` stops clearing steps. `record_failure` is refused with 409 unless the claim is `in_progress`, so a decided claim can never be put back in the queue and decided again.

The run tracks which claims it started in a `run_claims` table (`run_id`, `claim_id`), written by `start_claim` through a new required `run_id` in its body. Every claim is started as part of a run. `start_claim` refuses (409) a new claim once the run has started `cap` different claims, so the cap holds whatever the agent does. That lets `list_remaining` and the cap work from the backend's records rather than the agent's memory.

### How a run goes

1. `uv run -m agent --cap 5` calls `start_run`, and first puts any claim left `in_progress` by an earlier crashed run through `record_failure` ("The run stopped while working this claim").
2. The queue agent calls `list_waiting_claims`, writes its to-do list with `write_todos`, and calls `work_claim` for each claim, updating the list as it goes.
3. `work_claim` runs the claim agent; once the cap is reached the backend refuses a new claim and `work_claim` passes that refusal back. Otherwise it runs the claim agent and returns a line such as `CLM-1004: approve $215.00 (decided)`, `CLM-1007: failed (timeout), back in the queue` or `CLM-1007: failed twice, left for a handler`.
4. When the agent answers without calling a tool, the missed-claims check runs. When nothing remains, its final answer goes to `finish_run` as the summary and is printed.

`uv run -m agent CLM-1001` works one claim with the claim agent, with the same failure handling and one retry, in a run capped at one claim.

## Working through the phases

This plan is implemented one phase at a time, with the student's review between phases. This replaces "build every phase in order without stopping" in `docs/PROCESS.md` for this plan only.

For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Tick off its criteria here and update `docs/STATUS.md`.
4. Commit. The pre-commit hook runs the checks.
5. Stop and report: what was built and why, the files changed, the result of each criterion, and anything that surprised us or differs from this plan. The student reviews the commit with `git show HEAD`.
6. Wait. Fixes the student asks for go in as follow-up commits on the same phase. The next phase starts only when the student says so, for example "Please start phase 3".

After phase 6, run `npm run check` and report the results.

## Phase 1: The manual and sections in the backend

Builds the lookup the claim agent will use, and splits the instructions in two, so the agent work has real data to call.

- `backend/seed.py` also loads `data/claims_manual.md`; it still never opens `data/evals/` or `data/security/`.
- `backend/documents.py`: split a document on `## ` headings into numbered sections.
- Routes `list_sections` and `read_section` for `policy_wording` and `claims_manual`; 404 for an unknown document or section.
- `backend/instructions/queue.md` (a first short version) and `backend/instructions/claim.md` (moved from `backend/instructions.md`); `get_instructions` returns both.

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for the sections and the instructions
- [x] `GET /api/documents/claims_manual/sections` lists 14 sections, starting `{"number": "1", "title": "Purpose and scope"}`
- [x] `GET /api/documents/claims_manual/sections/9` returns "## 9. Repeat claims" and its text, and nothing from section 10
- [x] `GET /api/documents/policy_wording/sections/10` returns "## 10. How we work out your payment"
- [x] `GET /api/documents/claims_manual/sections/99` and `GET /api/documents/evals/sections` return 404
- [x] `GET /api/instructions` returns `queue` and `claim` texts
- [x] The seed test still asserts no path under `data/evals/` or `data/security/` is opened
- [x] `npm run check:python` passes

## Phase 2: Runs, to-do lists and failures in the backend

Builds the records and rules a long run needs, before any agent uses them.

- Tables `runs` and `run_claims`; column `attempts` on `claims`.
- `start_claim` takes a `run_id`, refuses a new claim past the run's cap, records the claim in `run_claims`, and keeps earlier steps. The pilot's command line starts a run so it keeps working.
- `record_failure`: adds an `error` step; first failure back to `waiting`, second `decided` as a refer with the reason "The agent could not finish this claim after 2 tries: <error>. A handler should decide it." and policy section "None".
- Routes `start_run`, `get_latest_run`, `set_todos`, `finish_run`, `list_remaining`.

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for each rule below
- [x] A run with cap 1 refuses a second claim with 409 and leaves it `waiting`; a retry of its first claim is allowed
- [x] `set_todos` then `get_latest_run` returns the list as stored; a status outside the four is refused with 422
- [x] `record_failure` on an `in_progress` claim moves it to `waiting` with `attempts` 1 and an `error` step; started again, its earlier steps are still there
- [x] A second `record_failure` leaves it `decided` as a refer with payout 0 and the reason above
- [x] `record_failure` on a waiting or decided claim returns 409, and its decision is unchanged
- [x] For a run with cap 2 that started one claim, `list_remaining` returns every waiting claim; after a second claim starts, only waiting claims the run started (none until one fails)
- [x] `/openapi.json` still shows an `operation_id` and summary on every operation and no optional inputs
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 3: The claim agent as a subagent

Brings the pilot's agent up to the new work: sections in place of whole documents, the new model, retries, and failures that never leave a claim stuck.

- Tools `list_sections(document)` and `read_section(document, number)` replace `get_policy_wording`. A `read_section` call is posted as a step of kind `read`, such as "Claims manual: 9. Repeat claims".
- Middleware on the claim agent: `ModelRetryMiddleware` and `ToolRetryMiddleware` (two retries with backoff, then raise rather than carry on), and `ModelCallLimitMiddleware` to stop a runaway claim.
- `agent/attempt.py`: `attempt_claim(claim_id, run_id, llm)` runs the claim agent in a fresh thread; on an exception or no decision it calls `record_failure`; it returns the one-line result.
- `backend/instructions/claim.md` rewritten from the wording and the manual: work a claim in the manual's order (section 4), look up the sections each step needs, check documents (5), the payout method (6 and wording 10), interpretation notes (7), story and documents that disagree (8), repeat claims (9) and meals without receipts (10). It names sections to look in; it does not copy them.
- Default model `deepseek/deepseek-v4.1-flash` with low reasoning effort.
- The single-claim command `uv run -m agent CLM-1001` uses `attempt_claim`, trying once more if the first attempt fails. Until phase 4 the whole-queue command does the same for each claim.
- Built as: the section read is carried in the `read_section` tool's artifact, so the step names the document and section without parsing text.

Success criteria:

- [x] `uv run pytest agent -q` passes with a stub model, never a real one
- [x] A stub-model run that calls `read_section("claims_manual", "9")` posts a `read` step naming the section, and the claim ends `decided`
- [x] A stub model that raises on its first call: the claim goes back to `waiting` with an `error` step, and `attempt_claim` returns a "back in the queue" line
- [x] The same failure twice leaves the claim `decided` as a refer, and the line says "left for a handler"
- [x] A stub run that ends with no decision counts as a failure, not a referral
- [x] A test asserts no agent code references `data/` and the tools only call the backend
- [x] `test_model_name`: default `deepseek/deepseek-v4.1-flash`, `MODEL_NAME` overrides it
- [x] With the backend running after a reseed, `uv run -m agent CLM-1001` on the real model prints a decision, and its steps show `read` steps for the sections it used (run against a freshly seeded scratch backend: approve $420.00 under 3. Trip Delay, 10 sections read)
- [x] `npm run check:python` passes

## Phase 4: The queue agent

Builds the agent that runs the queue and the command line that starts it.

- `agent/queue_agent.py`: `work_queue(cap, llm, claim_llm)` starts a run, recovers stale `in_progress` claims, runs the queue agent and posts its summary with `finish_run`.
- `agent/queue_tools.py`, built for one run: `list_waiting_claims`, `write_todos(todos)`, `work_claim(claim_id)` (calls `attempt_claim`; past the cap it returns the backend's refusal).
- `agent/middleware.py`: the missed-claims check, an `after_model` hook that jumps back to the model with the claims `list_remaining` returns, at most three times.
- `ModelRetryMiddleware` on the queue agent too, and a recursion limit large enough for 25 claims.
- `backend/instructions/queue.md`: plan the run as a to-do list, keep it up to date, work each claim through `work_claim`, retry a claim that comes back to the queue, leave claims past the cap alone, finish with a short summary for the handlers.
- `agent/__main__.py`: `uv run -m agent` (the whole queue), `uv run -m agent --cap 5`, `uv run -m agent CLM-1001`. Each step of the queue agent is printed as it happens.
- Built as: `attempt_claim` starts the claim itself and reads a refusal from the response, so `run(claim_id, thread_id)` works a claim that is already started. Catching the refusal as an exception was unreliable: in tests the client raises `httpx2.HTTPStatusError`, not `httpx.HTTPStatusError`.

Success criteria:

- [x] `uv run pytest agent -q` passes with stub models only, with these tests:
- [x] To-do list: a stub queue agent's `write_todos` calls are stored and `get_latest_run` shows the last list
- [x] Cap: with cap 2, a stub that tries three claims has the third refused; exactly two claims leave `waiting` and the other 23 stay `waiting`
- [x] A failing claim does not stop the run: the claim agent raises on one claim and the next claim is still worked and decided
- [x] Retry: a claim that fails once goes back to `waiting`, the queue agent works it again, and it ends `decided` with its own decision
- [x] Failing twice: the claim ends `decided` as a refer for a handler, and the run goes on
- [x] Missed claims: a stub that tries to finish with a claim left within its cap gets a message naming it, works it, then finishes; a stub that ignores it is let go after three nudges
- [x] Stale claims: a claim left `in_progress` before the run starts is put back in the queue
- [x] `finish_run` stores the stub's summary
- [x] After a reseed, `uv run -m agent --cap 5` on the real model works five claims, prints each line and a summary, and `GET /api/claims` shows 20 still `waiting` (scratch backend, 1 min 42 s: CLM-1001 to CLM-1005 approved, CLM-1003 at $3,750.00 waiting for sign-off unpaid, the rest paid, to-do list all done)
- [x] `npm run check:python` passes

## Phase 5: The dashboard

Shows the run, what the agent read and both sets of instructions.

- Queue page: a "Current run" panel above the table with the to-do list (To do in Sea Green, In progress in Marigold, Done in Cerulean, Left for a handler in Coral, with readable text in light and dark), the cap, the start time and, when finished, the summary. "No run yet" when there is none. Polls every two seconds with the queue.
- Claim page: a "What the agent read" panel listing the `read` steps; the steps list labels `read` and `error` steps.
- Instructions page: two sections, "Running the queue" and "Working a claim", read only.
- Built as: the instructions page was done in phase 1. The browser checks ran through the project's own Playwright Chromium against a scratch backend (port 8002) and dashboard (port 5175), because the Playwright MCP browser was held by another session. The queue instructions now ask for a plain-text summary, since the panel shows it as written.

Success criteria:

- [x] `vitest` tests cover the run panel (empty, in progress, finished with summary), the read panel and both instructions sections, with a mocked `fetch`
- [x] With `npm run dev` and a run started through the API, Playwright MCP shows the to-do list on the queue page update without a reload when `set_todos` changes it
- [x] A claim page with `read` steps lists the sections read
- [x] The instructions page shows both texts from `GET /api/instructions` and no way to edit them
- [x] Screenshots in light and dark mode match `docs/BRAND.md`
- [x] `npm run check:ts` passes with strict TypeScript, no `any`, and coverage of at least 80%

## Phase 6: End-to-end tests, a live run and handover

Locks the new screens in, proves the whole thing on the real model, and brings the documents up to date.

- E2E tests (through the API, never a model): the run panel shows a to-do list and its summary; a claim page lists the sections read; the instructions page shows both sets; the existing tests updated for the new instructions.
- `docs/SPEC.md`: the manual moves out of "Not for now"; decisions follow the wording and the manual; one run works the queue with a to-do list; failed claims are retried once, then left for a handler.
- `docs/TECH_STACK.md`: the two agents and their entry points, the middleware, the new default model.
- `docs/STATUS.md`: what is built and the commands, including `uv run -m agent --cap 5`.

Success criteria:

- [x] `npm run e2e` passes
- [x] `npm run check` passes in full
- [x] After `uv run -m backend.seed`, `uv run -m agent --cap 5` on the default model works five claims on its own; in Playwright MCP the queue page shows the to-do list filling in and being ticked off, then the summary (watched with the project's Playwright Chromium on a scratch backend: planned at 6 s, one claim ticked off every 15 to 18 s, summary at 86 s)
- [x] Each of the five claim pages shows its steps and the sections the agent read; the other 20 claims stay `waiting`, and none is left `in_progress`
- [x] No claim has two payments, and every approval over $1,000 is `awaiting_signoff` with no payment
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is
