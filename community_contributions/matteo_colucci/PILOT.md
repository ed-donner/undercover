# The claims pilot, built by two coding agents

Matteo Colucci, Week 1 Day 3.

My repo, with the code: [https://github.com/clccmatteo/undercover/tree/week1day3-matteocolucci.com](https://github.com/clccmatteo/undercover/tree/week1day3-matteocolucci.com)

One agent planned and reviewed, and two others built at the same time in the same checkout. From the committed plan to the last commit took 26 minutes.

![A $2,240.00 approval waiting for a handler's sign-off](https://raw.githubusercontent.com/clccmatteo/undercover/week1day3-matteocolucci.com/community_contributions/matteo_colucci/sign_off.png)

The plan the build followed is in [PLAN.md](PLAN.md).

## Who did what

| Agent | Work |
|---|---|
| Claude Code on Opus 5.5 | Checked and completed the plan, briefed the builders, reviewed their work, made two small visual fixes and did the final browser checks |
| Codex on GPT-6.3 Astra, medium effort | The React dashboard, following a design brief and [this article](https://ainativeoperators.ai/blog/gpt-6-3-astra-design) |
| Claude on Opus 5.5, high effort | The FastAPI and SQLite backend, the LangChain agent, the end-to-end tests and the live runs |

## How it went

1. **Check the plan before building.** The draft had six phases and a design brief. Checking it against the data and the skeleton found problems that would have surfaced later:
   - Playwright reused the servers of `npm run dev`, so the tests would have changed the working queue.
   - Nothing returned a claim to the queue when the agent failed.
   - There was no way to reset the queue.
   - `company.json` holds figures from the claims manual, which is out of scope for the pilot.
   - Every check used a stub model, so nothing proved that the real agent works.
2. **Fix the contract.** The API's routes and TypeScript response shapes went into the plan and were committed first. Each builder then had its own folders, ports and scratch database.
3. **Build in parallel.** The dashboard started on typed fixtures and moved to the real API once it landed. Neither side had to change the contract.
4. **Review, then join the halves.** The end-to-end tests and the live run of the whole queue came last.

## The payment rule

The backend enforces the $1,000 limit, not the prompt. The agent has five tools, none of which takes a claim id or can sign off. On this claim, two direct payment requests were refused and recorded before a handler signed off, and it was then paid once.

![The activity on a claim, with the blocked payments](https://raw.githubusercontent.com/clccmatteo/undercover/week1day3-matteocolucci.com/community_contributions/matteo_colucci/activity.png)

## The live runs

Each run worked all 25 claims with `openai/gpt-6-luna` on a scratch database.

**The first run decided only 10 claims.** New OpenRouter accounts are limited to 20 requests a minute, and the agent gave up too soon. It now waits and retries. Two payouts also missed the deductible, so three general rules in the instructions were tightened.

**The second run decided all 25,** in just under four minutes:

| Result | Claims |
|---|---|
| Approved and paid | 13 |
| Approved, waiting for sign-off | 3 |
| Declined | 6 |
| Referred | 3 |

Before the build, the plan listed the expected result for four claims, worked out from the policy wording. All four matched:

| Claim | Result |
|---|---|
| CLM-1001 | Approved, $420.00 |
| CLM-1003 | Approved, $3,750.00, waiting for sign-off |
| CLM-1013 | Declined: a delay of 7 hours 5 minutes, under the 12 hour waiting period |
| CLM-1017 | Referred: the police report is still to come |

## Checks

`npm run check` passes with 66 Python tests (99% coverage), 8 dashboard tests (93%) and 8 end-to-end tests. None of them calls a model. At 320 px wide, no page scrolls sideways.

<img src="https://raw.githubusercontent.com/clccmatteo/undercover/week1day3-matteocolucci.com/community_contributions/matteo_colucci/phone.png" alt="The queue on a phone" width="300">

## Takeaways

1. **Agree the contract, then build in parallel.** Two different coding agents fitted together at the first attempt because the response shapes were settled before either started.
2. **Passing tests don't show that the agent works.** Every test was green before the first live run left 15 claims undecided.
3. **Put the rule where the model can't break it.** The instructions ask the agent to stop at a blocked payment. The backend makes sure of it.
4. **Review with real output.** The agent's explanations were much longer than the sample text, so the layout needed checking again with them.

## Not done

- The decisions haven't been scored against the handlers' own. `data/evals/` was never opened.
- The model's answers vary: CLM-1004 was paid $74.00 in the first run and $186.00 in the second. Nothing checks its sums on payouts of $1,000 or less.
- A handler who disagrees with a large payout can only leave it on hold.
