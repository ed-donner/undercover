# Week 2 Day 4 for ResumeScreener: a swarm of screeners, and the lock that made 25 no faster than 5

ResumeScreener is my own version of UnderCover: it screens job applications against a rubric instead of deciding claims. This build follows Ed's swarm brief: a dispatcher works up to N applications at once, and a Scoreboard compares evaluations on a labelled set. The code is on my fork, on the [`week1day3-shashankj` branch](https://github.com/shark79/undercover/tree/week1day3-shashankj/community_contributions/shashank-jams). The plan is [`docs/PLAN_SWARM.md`](https://github.com/shark79/undercover/blob/week1day3-shashankj/community_contributions/shashank-jams/docs/PLAN_SWARM.md).

## 1. What was built

- **A dispatcher with no model** ([`agent/dispatcher.py`](https://github.com/shark79/undercover/blob/week1day3-shashankj/community_contributions/shashank-jams/agent/dispatcher.py)), in the shape of `labs/week2day4.ipynb`. `list` asks the backend for the run's applications, `fan_out` sends one `Send` per application, and `work` runs the screener graph on it. LangGraph's `max_concurrency` is N, from 1 to 25. It replaced the LLM queue agent.
- **Retries capped at 3:** a `RetryPolicy` on rate limits and timeouts. On the last attempt the application is parked, keeping its attempt and freeing its slot, for the next dispatch.
- **Evaluations on copies** of 25 labelled applications, scored by the backend:
  - decision accuracy
  - cost of mistakes: a wrongful reject costs $2,000, a wrongful approve $150, a needless hold $40
  - straight-through rate
  - model cost
  - seconds from first start to last finish
  - the slowest application, and seconds per application
  
  Each evaluation is also recorded as a Langfuse experiment.
- **The dashboard:** start a dispatch or an evaluation with any N, and a Scoreboard with every measure.
- **One Langfuse trace per run:** `Swarm N=<n>` or `Evaluation N=<n>`, with every `screen <id>` nested inside it.

## 2. Problems along the way, and the fixes

| Problem | Fix |
|---|---|
| The shared checkpoint pool was a `@cache` with no lock, so 25 branches arriving together could each build a pool. | The dispatcher builds the pool before the fan-out. A test with a slow pool covers it. |
| The dashboard repeated the 1 to 25 limit, so the rule lived in two places. | The backend refuses with a 422 and its own message, and the dashboard shows that message. |
| A test of the background thread patched `Thread.start` for the whole process, so it passed trivially. | It patches only the service's own `threading`. |
| Each screen was its own root trace in Langfuse, so a swarm couldn't be seen as one. | The dispatcher passes one handler and the run's session. A screen already inside a trace adds no handler of its own. |
| **N=25 took about as long as N=5.** | See below. |

## 3. Why 25 agents were no faster than 5

The first two evaluations:

| | N=5 | N=25 |
|---|---|---|
| Seconds, first start to last finish | 252.8 | 214.1 |
| Seconds per application | 43.4 | 191.9 |
| of which in the model (5 calls) | 13.3 | 13.9 |
| of which outside the model | 30.1 | 178.1 |

The model was no slower at N=25. Everything around it was. The backend counted 2,251 writes that had waited 1,093 seconds in all for one lock.

**The cause.** Every write to the backend took one `pg_advisory_xact_lock` for the whole database: each recorded step, model call and work span (about 45 per application), as well as the writes that check something first. I added it in the harness build, as SQLite's `BEGIN IMMEDIATE`, to close a real race: two starts both reading "4 of 5 slots busy" and both going ahead. On a local SQLite file the lock is held for microseconds. When the durable build moved the records to Supabase, I carried it over unchanged. Each transaction then held it for its round trips over the network, so the backend managed about 5 writes a second whatever N was: 25 × 45 writes ÷ 5 ≈ 225 seconds.

**How Ed's build differs.** His backend commits plain transactions with no lock. The dispatcher alone hands out the work, each claim appears once in the list, LangGraph caps the branches, and only one run goes at a time, so there's nobody to race. His N=25 dispatch worked 19 claims in 30 seconds.

**The fix.** Lock only the rows a write checks:
- **Writes that only add rows** (steps, model calls, work) lock nothing.
- **A write that checks one application** reads that application's row with `SELECT … FOR UPDATE`. A second request on the same application waits, then sees the first one's result and is refused. Two different applications never wait for each other.
- **A write in a run** locks the run's row before it reads the run's status, so the run can't finish between the check and the write, and the N count goes one start at a time. A copy's screen takes this lock shared, so screens don't wait for each other.
- **Starting a run** keeps an advisory lock, because there's no row to lock yet. That's once per run.
- **Locks are always taken application first, then run**, so they can't deadlock.

Two independent reviews caught what my first version missed:
- I had read the run's status before locking the run, so a start could still land in a run that had just finished.
- No test failed if a write lost its lock. The tests run on SQLite, which locks the whole file anyway. A spy on the lock helpers now fails the suite if any write stops taking its lock, or takes it in the wrong order or mode.

## 4. Results after the fix (one evaluation at each N, GPT-6 Luna at low effort)

| | N=5 before | N=5 after | N=25 before | N=25 after |
|---|---|---|---|---|
| Seconds, first start to last finish | 252.8 | **205.3** | 214.1 | **140.7** |
| Seconds per application | 43.4 | 35.0 | 191.9 | 117.1 |
| of which in the model | 13.3 | 15.4 | 13.9 | 16.3 |
| of which outside the model | 30.1 | 19.5 | 178.1 | 100.7 |
| Model cost | $0.048 | $0.049 | $0.048 | $0.048 |

In Langfuse, `Evaluation N=25` starts all 25 screens in the first second and finishes in 2m 44s. `Evaluation N=5` works them in five waves and takes 3m 31s.

**What it means**

1. **N=25 is now a third faster than N=5,** where before it was barely faster. Both got faster, because N=5 had been waiting on the lock too.
2. **The model was never the bottleneck.** It took 13 to 16 seconds an application at every N, and cost about $0.048 a run at every N.
3. **N=25 still spends about 100 seconds an application outside the model.** My guess is the 4-connection pools, one in the backend and one for the checkpoints, which every step goes through. I haven't measured that yet. Ed's build measured 0.37 seconds a step at N=25 with the same pool size.
4. **Quality can't be compared from these runs.** N=5 scored 84% accuracy with $2,150 cost of mistakes, and N=25 scored 92% with $150. But that's one run each, and a single wrongful reject is $2,000. N changes the speed, not the decisions, so the difference is noise until several runs per N agree.

**Takeaway:** when concurrency doesn't buy speed, split each item's time into model time and everything else before blaming the model. A lock that's harmless on a local file becomes the bottleneck over a network. Lock only what a write checks, and test that each write takes its lock, because a test database that locks everything will pass whether it does or not.
