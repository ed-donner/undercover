# My UnderCover harness (Week 1 Day 5)

My build is on my fork: [cjerochim/undercover, branch chris_jerochim](https://github.com/cjerochim/undercover/tree/chris_jerochim). The plan I worked from is [docs/PLAN_HARNESS.md](https://github.com/cjerochim/undercover/blob/chris_jerochim/docs/PLAN_HARNESS.md), and my review of the result is [docs/HUMAN_REVIEW_HARNESS.md](https://github.com/cjerochim/undercover/blob/chris_jerochim/docs/HUMAN_REVIEW_HARNESS.md).

![The queue after a live run: the run card open to its to-do list and summary](harness-queue.png)

![A claim the agent approved, in dark mode, with the 15 sections it read](harness-claim.png)

## What I did

My coding agent planned the harness from `docs/HARNESS.md`, I reviewed the plan, and it built in five phases, one commit each:

1. Documents by section, runs with to-do lists, and releasing a claim that failed
2. The claim agent reads only the sections it needs, runs on DeepSeek V4.1 Flash and fails cleanly
3. The queue agent plans the run, hands each claim to a fresh claim agent, retries and checks before finishing
4. The run's to-do list, what the agent read and claims left for a handler, in the dashboard
5. A live run of five claims, and the docs brought up to date

The harness enforces the run's rules in code, not in the prompt: `work_claim` refuses a claim past the cap, and `finish_run` refuses while a claim within the cap is still waiting.

## The UI

- The run card collapses to one progress bar with inverted text, and opens to the full to-do list and the run's summary.
- With no run yet, the same bar shows the command to start one, as a chip that copies it.
- Each claim page lists what the agent read, each section of the wording and the manual once, next to its trace.
- A claim left for a handler shows as Needs a handler, in the blue the brand keeps for what waits on a handler.
- Below 1280px the hero spans the full width with the queue and decisions beneath, and the claim page's side cards spread across the width once they wrap below the claim.

## The review and the refactor

After the build I reviewed the code myself. The backend was one 618-line file, and the agent's HTTP client lived in the claim agent's file. I wrote up a clean-architecture refactor, then had a subagent argue against it with `docs/CODE_STANDARDS.md` in hand. About half of my proposal didn't survive: a settings module, a routes module per agent and a separate rules file were all ceremony at this size. What I kept:

- The backend split by feature: `claims.py`, `records.py` and `runs.py`, with shared helpers in `db.py`, and `main.py` only wiring the app.
- The agents' API client in its own `agent/api.py`, and `.env` loaded only by the command line.
- No change to the API: a snapshot of the OpenAPI schema now fails the tests on any change that isn't deliberate.

I then tightened the checks: pyright in strict mode, coverage floors raised to 95% with branches counted, and a process step for an independent review before handing work over.

## How it did

I ran five claims live on DeepSeek V4.1 Flash at low effort:

- CLM-1004 approved at $186.00, CLM-1023 at $61.00 and CLM-1025 at $71.00, all paid
- CLM-1013 declined
- CLM-1019 referred

The other 20 claims stayed waiting. Each claim read 8 to 16 sections, so a claim costs more than its decision suggests. I haven't scored it against the handlers' decisions yet; that comes with the evaluations in Week 2.

## My takeaways

- **Argue against your own refactor.** A reviewer that saw only the code and the standards cut half of my plan and found a real bug, which my own review had missed.
- **Race safety lives in one SQL statement.** Python's sqlite3 takes the write lock only at the first write, so a status read in Python and then written can let two requests through. The review found that two identical decisions racing each other got a 409 instead of the same result. A test that races them now proves the fix.
- **Rules the harness must keep belong in code.** The cap and the check for missed claims are refusals from the tools, so the model can't talk its way past them.
- **Freeze what other parts depend on.** The dashboard and the agents depend on the API, so the API is now a snapshot that only changes on purpose.
