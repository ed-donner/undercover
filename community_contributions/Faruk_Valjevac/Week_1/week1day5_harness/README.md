# Week 1 Day 5: the agent's harness, with a to-do list, retries and the claims manual

My build of the Week 1 Day 5 harness is on my fork, on the branch **[week1day5-FarukValjevac](https://github.com/FarukValjevac/undercover/tree/week1day5-FarukValjevac)**. It builds `docs/HARNESS.md` from the plan in `docs/PLAN_HARNESS.md`, then reworks the code after the human review in `docs/HUMAN_REVIEW_HARNESS.md`. The branch also carries my Week 1 Day 3 pilot, which the harness builds on.

## What it does

- **One run works the whole queue.** A queue agent lists the waiting claims, chooses the order and writes a short summary for the handlers. `uv run -m agent --max 5` caps a run, and `uv run -m agent CLM-1001` still works one claim.
- **A to-do list the handlers can watch.** The queue agent keeps a to-do list that the backend stores. The queue page shows it, with each item to do, in progress, done or left for a handler, and the run's summary.
- **A fresh claim agent for each claim.** `work_claim` runs a new claim agent on a clean thread and reports back one line, built from the backend's record of the claim.
- **The claims manual, looked up by section.** The backend splits the policy wording and the manual into numbered sections. The claim agent lists and reads only the sections it needs, and the claim page shows them under "Sections read".
- **Problems put right automatically:**
  - Failed model calls are retried with backoff, and a claim agent is stopped after 30 model calls.
  - A claim that fails before its decision goes back in the queue; after a second failure it becomes `needs_handler`.
  - A new run releases claims that an earlier run left in progress.
  - Middleware sends the queue agent back to any claim still waiting within its cap.
  - The backend still prevents a claim being decided or paid twice.
- **Model:** `deepseek/deepseek-v4.1-flash` at low effort by default. `MODEL_NAME` still overrides it.
- **Instructions:** the instructions page shows both sets, one for running the queue and one for working a claim. Each gives a goal and the rules to keep, not a script.

## Structure, after the review

- **`agent/api.py`:** every backend call and the base URL.
- **`agent/tools.py`:** every tool, with the run's state passed through `context_schema` and `ToolRuntime`.
- **`agent/harness.py`:** the model, the middleware and the two agents.
- **`agent/claims.py`:** UnderCover's own rules.
- **`backend/models.py`** and **`backend/documents.py`:** the request models and the document sections, moved out of `backend/main.py`.
- **`docs/CODE_STANDARDS.md`** and **`docs/PROCESS.md`** now require this structure, and a review of each phase's diff before it is committed.

## Testing

- **`npm run check` passes:**
  - Python: ruff, pyright and 51 pytest tests at 99% coverage.
  - Dashboard: ESLint, Prettier, tsc and 12 vitest tests at 99% coverage.
  - End to end: 7 Playwright tests.
- **Stub-model tests** for each new behavior: the to-do list, the cap, a failure that doesn't stop the run, a retry, a claim left for a handler, the check for missed claims, and no claim decided twice.
- **Live run:** after a reseed, `uv run -m agent --max 5` on the default model worked five claims on its own. Four were decided and CLM-1003 is waiting for sign-off at $3,750. All to-do items ended done, and the other 20 claims stayed waiting.

## Trying it

- Check out the branch, then run `npm run reseed`: the schema changed.
- **New claim state:** `needs_handler`, shown as "Needs a handler", for a claim that failed twice.
- **Not scored yet:** the decisions haven't been scored against `data/evals/`.
