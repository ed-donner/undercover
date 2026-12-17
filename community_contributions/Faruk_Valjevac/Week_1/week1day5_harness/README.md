# Week 1 Day 5: the agent's harness, with a to-do list, retries and the claims manual

My build of the harness is on the **[week1day5-FarukValjevac](https://github.com/FarukValjevac/undercover/tree/week1day5-FarukValjevac)** branch of my fork. It builds `docs/HARNESS.md` from `docs/PLAN_HARNESS.md`, then reworks the code after the human review in `docs/HUMAN_REVIEW_HARNESS.md`. The branch also carries my Week 1 Day 3 pilot, which the harness builds on.

## What it does

- **One run works the whole queue.** A queue agent chooses the order, keeps a to-do list the queue page shows, and hands each claim to a fresh claim agent on a clean thread. `uv run -m agent --max 5` caps a run.
- **The claims manual, by section.** The backend splits the policy wording and the manual into numbered sections, and the claim agent reads only the ones it needs. The claim page lists them under "Sections read".
- **Problems put right automatically.** Failed model calls are retried with backoff, a claim agent stops after 30 model calls, a claim that fails twice becomes `needs_handler`, and a new run releases claims an earlier run left in progress.
- **After the review:** every backend call in `agent/api.py`, every tool in `agent/tools.py` with the run's state passed through `context_schema` and `ToolRuntime`, the harness in `agent/harness.py`, and UnderCover's rules in `agent/claims.py`.

`npm run check` passes: 51 pytest and 12 vitest tests at 99% coverage, and 7 Playwright tests. On a live run, `--max 5` on `deepseek/deepseek-v4.1-flash` decided four claims and left CLM-1003 waiting for sign-off at $3,750. Run `npm run reseed` first, as the schema changed.

## What I learned

- **Passing tests aren't a passing review.** Every check was green, yet the human review found more than 20 hard-coded URLs, two ways to call the backend and the harness mixed with UnderCover's rules. I added the module layout and a review of each phase's diff to `CODE_STANDARDS.md` and `PROCESS.md`.
- **An agent needs a goal, not a script.** My first instructions were step-by-step workflows, which is just code written in English. Each set now gives a goal and the rules to keep.
- **A fresh agent per claim keeps the queue agent small.** It only sees one line per claim, so a long queue doesn't fill its context.

The decisions haven't been scored against `data/evals/` yet.
