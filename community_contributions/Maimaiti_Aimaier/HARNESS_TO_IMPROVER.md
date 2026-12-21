# Maimaiti Aimaier: UnderCover from the harness to the improver

My builds from Week 1 Day 5 to Week 2 Day 5 carry on from my pilot ([PILOT.md](PILOT.md)) on the `week1day3-omar` branch of my fork:
https://github.com/omarkusan/undercover/tree/week1day3-omar

Each build went the same way: my coding agent wrote a plan from the day's brief, I reviewed it, and it built the plan in phases, one commit each, with the checks passing on every commit. The plans are in `docs/` on that branch.

## What I built

1. **The harness** ([PLAN_HARNESS.md](https://github.com/omarkusan/undercover/blob/week1day3-omar/docs/PLAN_HARNESS.md)): the agent looks up the claims manual and the policy wording section by section, puts a failed claim right on its own, and works the queue in one run with a to-do list on the dashboard.
2. **Durable state** ([PLAN_DURABLE.md](https://github.com/omarkusan/undercover/blob/week1day3-omar/docs/PLAN_DURABLE.md)): the payout rules in the backend, every claim traced in Langfuse, our records on Supabase, and the claim agent as a hand-written LangGraph graph that saves its progress after every step. It waits for a handler's sign-off with `interrupt()`, and a small agent service picks the claim back up as soon as the handler signs off.
3. **The swarm** ([PLAN_SWARM.md](https://github.com/omarkusan/undercover/blob/week1day3-omar/docs/PLAN_SWARM.md)): a dispatcher with no model that fans the claims out with `Send` to up to 25 claim agents at once, the cost and time of every claim, evaluations on copies of the labelled claims, and a scoreboard.
4. **The improver** ([PLAN_IMPROVE.md](https://github.com/omarkusan/undercover/blob/week1day3-omar/docs/PLAN_IMPROVE.md)): handlers sign in with Supabase Auth, the claim agent's configuration is kept in versions, a judge grades each explanation, and an improver agent runs rounds of improvement from the dashboard. It proposes one change, waits for a senior handler to approve or reject it with a reason, and the backend keeps the new version or rolls it back by UnderCover's rule.

## The runs

- At 25 claim agents at once, each claim took three times as long as at 3. The model wasn't why: most of the time went waiting for one of the 4 database connections each process keeps, since Supabase's free plan allows 15 in all.
- On the evaluation set, version 1 got 84% of decisions right and 80% with the payout too, with 88% straight through.
- Two rounds of improvement each tried a new version, at 92% and 94% on the held-out set against version 1's 88%. Both were rolled back, since neither gained more than the noise allowance of 10 points. Version 1's two held-out runs came out within 2% of each other on every measure.
- In round 1 the improver's first change was rejected with the reason that each new rule should cite its section of the wording or the manual, and its second change did.
- The improver build's live runs, both rounds included, cost $0.30.

## Takeaways

- The rule that keeps or rolls back a version is what makes self-improvement safe: a version has to beat the noise on claims the improver never sees, or it goes.
- A rejection with a clear reason steers the improver: its next change did what the reason asked.
- Live runs found what the tests didn't: a dashboard refreshing faster than Supabase could answer, and a computer clock a few seconds slow that made every sign-in look expired.
