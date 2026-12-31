# UnderCover Pilot — Week 1, Day 3

This is my implementation of the fictional UnderCover training pilot from Ed Donner's AI FDE course. I used Claude Code as the coding agent and reviewed the plan, the running application and its reported test results.

## What was built

- A React, Vite and TypeScript dashboard for reviewing a queue of travel insurance claims.
- A FastAPI backend with SQLite for claims, decisions, payment records and activity history.
- A LangChain agent that reads the policy and claim information through backend tools, then records its decision.
- Human sign-off for simulated payouts above $1,000, with the rule enforced in the backend.
- A read-only instructions view and a trace of the agent's activity.

The dashboard follows the brand choices I prepared for this exercise. The code was implemented with Claude Code, not written independently line by line.

## Results

The local test and run reports recorded:

| Check | Result |
|---|---:|
| Fictional claims processed | 25/25 |
| Decision recorded — no payout sign-off pending | 22 |
| Waiting for human sign-off | 3 |
| Python tests passed | 55 |
| Dashboard tests passed | 15 |
| Browser tests passed | 5 |
| Python test coverage | 97% |

Seven of the 22 claims with no payout sign-off pending were referred for human judgment. The linters and type checks passed, and the Lefthook pre-commit hook is installed. The code is on the branch `week1day3-faiz-share` in my fork.

## What I took away

The most important lesson for me was accountability. If the agent makes a wrong decision, who is accountable? That question matters more than simply watching an agent write code.

I saw how the specification, a phased plan, acceptance criteria, automated checks, and human sign-off fit together. Reviewing the actual claims helped me understand why the user interface and the agent should communicate through a controlled backend instead of accessing the database directly.

A useful finding was that one claim had an incorrect payout even though the software tests passed. Its payment remained on hold. This reminded me that passing software tests is not the same as validating the correctness of AI decisions.

## Limitations

The pilot is a local training exercise, not a production insurance system. It uses fictional training data and simulated payments. The formal decision-accuracy evaluation is outside this checkpoint. The prototype does not verify the identity of handlers. No production readiness is claimed.

## Links

- Solution repository: [snap79/undercover, branch week1day3-faiz-share](https://github.com/snap79/undercover/tree/week1day3-faiz-share)

Thanks, Ed, for the practical exercise and for emphasizing that the human remains responsible for the work.
