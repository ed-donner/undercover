# UnderCover Pilot

Repository: https://github.com/sangeeths29/undercover/tree/week1day3-sam

## What I built

I directed Claude Code (Opus 5.5) to plan the pilot from `docs/SPEC.md`, reviewed the plan, then had it build the six phases in order. The plan in `docs/PLAN.md` has 54 checkbox success criteria, and each phase was one commit, with the pre-commit hook running the checks every time.

- **Backend (`backend/`):** FastAPI and SQLite, seeded from `data/` with 25 claims, 50 policies, 49 customers and 3 handlers. A claim moves through `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`. One `pay` function guards every payment. It refuses (403) a payout over $1,000 until a handler signs off, and refuses (409) any amount other than the approved payout.
- **Agent (`agent/`):** LangChain `create_agent` on GPT-6 Luna at low reasoning through OpenRouter. Its six tools each make one API call: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. The backend serves its instructions, and every model message, tool call and result is posted as a step for the dashboard. A refusal from the backend comes back to the model as text, so a blocked payment doesn't crash the run.
- **Dashboard (`dashboard/`):** React, Vite and strict TypeScript in UnderCover's brand, with light and dark mode. It has the queue with counts by status, and a claim page with the claim, policy, claim history, decision, payment, the agent's steps as they arrive, and a sign-off form for payouts over $1,000.
- **Checks:** `npm run check` passes: 53 pytest tests at 99% coverage, 23 vitest tests at 100% statement coverage, and 7 Playwright tests, including a handler's whole journey from the queue through a sign-off. The Playwright tests run on their own servers and database, so they never touch the dev data.

## How it fits together

The pilot is an AI agent in a harness with guardrails, with a human in the loop:

- **The agent** is the model, and it decides each claim. Nobody wrote a rule for any claim: it reads the claim, the policy and the policy wording in plain English, and uses judgment. That's why, as the scoring below shows, it can give a different answer on a second run, misread a line or make something up, and why the fix for most of its mistakes is something to read, the claims manual, rather than more code.
- **The harness** is everything built around the model: its instructions, its six tools, the backend they call and the steps it posts to the dashboard.
- **The guardrails** are the parts of the harness that block things. Whatever the agent tries, the backend refuses a payout over $1,000 without a handler's sign-off, and any amount other than the approved payout.
- **The human in the loop** is a handler, who signs off each payout over $1,000 on the dashboard. The agent can also refer a claim that needs someone's judgment, but the pilot only records the referral: there's no screen yet for a handler to work it.

The agent does most of the work, the guardrails stop the costly mistakes, and a person checks the big payouts.

## Results on the real model

The agent worked all 25 claims in about 5 minutes: 15 approved, 6 declined and 4 referred. The approvals of $1,000 or less were paid, and the three over $1,000 (CLM-1003, CLM-1008 and CLM-1011) were held for a handler's sign-off.

## How it scored against the handlers

UnderCover's handlers decided the same 25 claims by hand, and their answers are kept in `data/evals/`, out of the agent's reach. After the run, I scored the agent's decisions against them with the rules from the course's labs.

| Measure | Score |
|---|---|
| Accuracy (the right decision, and a payout within $1) | 17/25 |
| Decision accuracy (the right decision only) | 19/25 |
| Cost of mistakes | $2,363 |
| Straight-through rate (not referred) | 21/25 |

It got 14 of the 15 routine claims right, 3 of the 5 hard ones and none of the 5 that need the claims manual. The 8 mistakes have three causes:

- **It doesn't have the claims manual (5 claims, $2,140).** The spec leaves the manual out of the pilot, so the agent never saw its rules: proof of value for an item over $100 (CLM-1018), a review before paying a third claim in 12 months (CLM-1019), a loss to a wild animal treated as an accident rather than a theft (CLM-1020), a flat meal allowance without receipts (CLM-1022), and a duplicate claim sent to investigators rather than declined (CLM-1024). The duplicate alone cost $1,500, the price of a wrongful decline.
- **It misread the fine print (2 claims, $111).** It capped four shirts on one line of the claim as a set, when they're four items (CLM-1011). And it wrote that the airline confirmed the cause of a delay, when only the customer gave one (CLM-1025).
- **It was stricter than the company (1 claim, $112).** It refused a dress bought while a bag was delayed, because it was for a dinner (CLM-1004). The handler paid it as essential clothing.

My previous run also scored 17 of 25, but it got CLM-1025 right and CLM-1023 wrong. Both claims test the same rule, so the same score hid different mistakes.

## What the real model found that the tests didn't

The tests use a stub model, so they're fast and free, but four problems only showed up on the real model:

1. **A threading bug.** When the model called tools in parallel, FastAPI ran the database dependency and the endpoint on different threads, and SQLite refused, causing 500 errors. The fix was `check_same_thread=False`, with a test that reproduces the error.
2. **A skipped claim history.** The agent asked for the customer's history at the same moment it read the claim, before it knew the customer's id, and never retried. The instructions now say to read the claim first and to retry a refused call.
3. **A rate limit.** OpenRouter allows a new account 20 requests a minute, and the first run over the queue stopped at the sixth claim. The model now retries with backoff.
4. **Running out of credits.** Each request reserves credit for the model's longest possible reply, so the run stopped with a 402 error before the balance hit zero. The failed claim recorded an error step and stayed in progress, so it could be rerun on its own. Capping the model's replies at 4,096 tokens fixed it.

## Takeaways

- **Put the rules where the model can't bend them.** The $1,000 limit lives in the backend, not in the prompt, so it holds whatever the agent does.
- **Run the real model early.** Stub-model tests are necessary but not sufficient, and every one of the four problems above passed the tests.
- **Make the agent's work visible.** Posting every step to the dashboard is how I found the skipped claim history and the credit error.
- **The dashboard shows what the agent decided, not whether it was right.** The agent approved 15 claims, but only comparing each decision with the handler's shows that 17 of the 25 were right.
- **An agent only knows what you give it.** The pilot works from the policy wording alone, and 5 of the 8 mistakes, $2,140 of the $2,363, come from rules in the claims manual.
- **One run isn't a measurement.** Between two runs with the same model and data, CLM-1023 and CLM-1025 swapped decisions, while the totals stayed at 15, 6 and 4 and the score stayed at 17 of 25.
- **Check the reasons, not just the amounts.** One claim paid the right amount with a muddled reason, another said the airline confirmed a cause it never gave, and payouts under $1,000 go out with no human check.
- **My job was to direct and question.** The plan with success criteria made the build easy to review, and the interesting work was judging the agent's decisions.
