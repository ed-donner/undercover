# Pilot: the UnderCover claims platform

mh, Week 1 Day 3. The plan is in [PLAN.md](PLAN.md), a copy of `docs/PLAN.md` from my build.

## What I did

I used Claude Code as my coding agent, in two passes:

1. **First pass, with Haiku 5.5:** it planned the pilot in six phases and built them. All the checks passed.
2. **Second pass, with Opus 5.5:** I asked for the plan again. It reviewed the finished build against the spec, found gaps that the passing tests had missed, and planned and built four more phases.

## What was built

- **Backend:** FastAPI and SQLite. It holds the queue, the decisions, the payments and the agent's step log, and it enforces the $1,000 sign-off rule.
- **Agent:** LangChain, with three tools: read the claim, record the decision and pay. It reaches claims and its instructions only through the backend's API.
- **Dashboard:** the queue, each claim in full, the agent's steps, sign-off, and the agent's instructions, read only.
- **Checks:** 76 Python tests, 17 dashboard tests and 4 Playwright tests. No test calls a model.

## What the second pass found

- If a run failed between the decision and the payment, the claim showed as decided but could never be paid.
- If a payment failed after sign-off, the sign-off form disappeared and nobody could try again.
- Paying $1.00 of a $420.00 payout closed the claim.
- One model error stopped the whole queue.

The fix for the first three was one rule: a claim is `decided` only when nothing is left to do.

## How accurate is it?

I ran all 25 claims with `openai/gpt-6-luna` at low effort and scored them against the handlers' decisions:

- Decisions: 20 of 25 match
- Payouts: 17 of 25 match

Of the nine claims that differ, four are mistakes in reading the policy wording. For example, the agent counted a tuxedo jacket and trousers as two items when a suit is one. The other five need a rule from the claims manual, which the pilot leaves out.

The agent also approved and paid three claims that the handlers had referred, $611.00 in total. The $1,000 limit didn't catch them, because each one is small.

This is a single run and the prompt wasn't tuned to it, so it's a rough baseline. CLM-1001 isn't a blind result either: the coding agent saw the start of the answer file while it was planning.

## Takeaways

1. **Passing tests don't mean the build is finished.** The first pass had every check green and could still lose a payment. Reviewing the build against the spec found what the tests didn't ask about.
2. **Put the rules in the backend.** The agent tried to pay over the limit, and the backend refused.
3. **A payout limit isn't a check on quality.** It catches large mistakes and lets small wrong payments through.
4. **Run the real model early.** Live use found a SQLite threading error and a claim left stuck by a rate limit. The stub model tests had found neither.
