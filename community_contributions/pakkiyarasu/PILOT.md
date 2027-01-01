# Pilot: the UnderCover claims platform

Pakkiyarasu, Week 1 Day 3. The plan is in [PLAN.md](PLAN.md), a copy of `docs/PLAN.md` from my build. The code is on [my branch](https://github.com/Pakkiyarasu/undercover/tree/week1day3-pakkiyarasu).

## What was built

I used Claude Code as my coding agent, which planned the pilot and built it in six phases.

- **Backend:** FastAPI and SQLite. It holds the claims, decisions, sign-offs, payments and the agent's steps, and it enforces the $1,000 sign-off rule.
- **Agent:** LangChain's `create_agent` with six tools: read the claim, the policy, the claim history and the policy wording, then decide and pay. It has no sign-off tool, and its tools reach only the claim it is working.
- **Dashboard:** the queue, each claim in full with the agent's steps as they happen, sign-off, and the agent's instructions, read only.
- **Checks:** 40 Python tests, 10 dashboard tests and 4 Playwright tests. No test calls a model.

## One run of the queue

All 25 claims with `openai/gpt-6-luna` at low reasoning effort, in under four minutes:

| Decision | Claims | Amount |
|---|---:|---:|
| Approved and paid | 12 | $4,713.00 |
| Approved, waiting for sign-off | 3 | $7,140.00 |
| Declined | 6 | |
| Referred | 4 | |

## Scored against the handlers

| Claims | Decision matches | Decision and payout match |
|---|---:|---:|
| Routine (15) | 15 | 14 |
| Hard (5) | 4 | 4 |
| Needs the claims manual or the claim history (5) | 0 | 0 |
| **All (25)** | **19 (76%)** | **18 (72%)** |

- The pilot leaves out the claims manual, and four of the seven misses turn on a rule found only there.
- The agent approved and paid three claims that the handlers referred, $561.00 in total. All were far below the $1,000 limit, so no handler saw them.
- On one claim it found that the same loss had already been paid, but declined it where the handler referred it for investigation.

This is a single run, so it's a rough baseline.

## Takeaways

1. **Put the money rules in the backend.** Every payment goes through one function, so the limit holds whatever the model tries.
2. **Plan for a run that stops partway.** An undecided claim goes back in the queue, and an approved one within the limit is still paid, once.
3. **Return refusals to the model as text.** It can then correct itself, where an exception would end the run.
4. **A payout limit isn't a check on quality.** It stops large payments, and small wrong ones go straight through.
5. **A referral needs an owner.** In the pilot a referred claim counts as decided and nobody follows it up. A next step would be a queue for handlers to resolve them.
