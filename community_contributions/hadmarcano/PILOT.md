# hadmarcano: the UnderCover pilot

My build of the Week 1 Day 3 pilot is on the `week1day3-hadmarcano` branch of my fork:
https://github.com/hadmarcano/undercover/tree/week1day3-hadmarcano

## What I did

I planned the pilot from `docs/SPEC.md` with my coding agent (the plan is in `PLAN.md` here), reviewed it, then had it built in six phases, one commit each:

1. The backend's data: FastAPI on SQLite, seeded from `data/`, with a test that nothing reads the eval answer key
2. The claim workflow: four states (waiting, in progress, awaiting sign-off, decided), and a payment operation that refuses any payout over $1,000 until a handler signs off
3. The UnderCover Agent: `create_agent` on OpenRouter, loading its instructions from the backend and posting each tool call, result and reply as a step
4. The dashboard's queue and claim pages: React, Vite and TypeScript in the UnderCover brand, light and dark
5. The agent's activity updating live, handler sign-off and the read-only instructions page
6. Playwright tests on their own backend and fresh database, and the handover in `docs/STATUS.md`

Afterwards I added `npm run queue:reset` and `npm run queue:run`, to reset the queue and work all of it.

## How it went

On its first real run, the agent declined CLM-1001 under the general exclusion for events outside the trip dates. It missed that section 3 extends cover when a delay on the way home runs past the return date. One general rule in the instructions fixed it: read the benefit's own section before applying a general exclusion.

On the full queue, the agent approved 16 claims, declined 5 and referred 4. The three payouts over $1,000 (CLM-1003, CLM-1008 and CLM-1011) were held for sign-off, and none of them was paid without it. I haven't scored it against the handlers' decisions yet.

## Takeaways

- A rule that matters to the business belongs in the backend, not only in the prompt. The agent was told not to pay over $1,000, but the backend refuses the payment either way, and a test proves it with a stub agent that tries.
- Stub-model tests prove the plumbing, but only a real run shows how the agent reads the policy. The CLM-1001 mistake passed every test.
- Tuning the instructions on a queue claim is easy, and that's exactly why the held-out set matters for the evals.
- A plan with checkable success criteria for each phase made the review quick, and it made "done" mean something.
