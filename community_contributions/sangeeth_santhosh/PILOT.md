# UnderCover Pilot

Repository: https://github.com/sangeeths29/undercover/tree/week1day3-sam

## What I built

I directed Claude Code (Opus 5.5) to plan the pilot from `docs/SPEC.md`, reviewed the plan, then had it build the six phases in order. The plan in `docs/PLAN.md` has 54 checkbox success criteria, and each phase was one commit, with the pre-commit hook running the checks every time.

- **Backend (`backend/`):** FastAPI and SQLite, seeded from `data/` with 25 claims, 50 policies, 49 customers and 3 handlers. A claim moves through `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`. One `pay` function guards every payment. It refuses (403) a payout over $1,000 until a handler signs off, and refuses (409) any amount other than the approved payout.
- **Agent (`agent/`):** LangChain `create_agent` on GPT-6 Luna at low reasoning through OpenRouter. Its six tools each make one API call: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. The backend serves its instructions, and every model message, tool call and result is posted as a step for the dashboard. A refusal from the backend comes back to the model as text, so a blocked payment doesn't crash the run.
- **Dashboard (`dashboard/`):** React, Vite and strict TypeScript in UnderCover's brand, with light and dark mode. It has the queue with counts by status, and a claim page with the claim, policy, claim history, decision, payment, the agent's steps as they arrive, and a sign-off form for payouts over $1,000.
- **Checks:** `npm run check` passes: 53 pytest tests at 99% coverage, 23 vitest tests at 100% statement coverage, and 7 Playwright tests, including a handler's whole journey from the queue through a sign-off. The Playwright tests run on their own servers and database, so they never touch the dev data.

## Results on the real model

The agent worked all 25 claims in about 5 minutes: 15 approved, 6 declined and 4 referred. The approvals of $1,000 or less were paid, and the three over $1,000 (CLM-1003, CLM-1008 and CLM-1011) were held for a handler's sign-off. There's no accuracy score yet, because the handlers' answers stay out of the build until the evaluations later in the course.

## What the real model found that the tests didn't

The tests use a stub model, so they're fast and free, but four problems only showed up on the real model:

1. **A threading bug.** When the model called tools in parallel, FastAPI ran the database dependency and the endpoint on different threads, and SQLite refused, causing 500 errors. The fix was `check_same_thread=False`, with a test that reproduces the error.
2. **A skipped claim history.** The agent asked for the customer's history at the same moment it read the claim, before it knew the customer's id, and never retried. The instructions now say to read the claim first and to retry a refused call.
3. **A rate limit.** OpenRouter allows a new account 20 requests a minute, and the first run over the queue stopped at the sixth claim. The model now retries with backoff.
4. **Running out of credits.** Each request reserves credit for the model's longest possible reply, so the run stopped with a 402 error before the balance hit zero. The failed claim recorded an error step and stayed in progress, so it could be rerun on its own.

## Takeaways

- **Put the rules where the model can't bend them.** The $1,000 limit lives in the backend, not in the prompt, so it holds whatever the agent does.
- **Run the real model early.** Stub-model tests are necessary but not sufficient, and every one of the four problems above passed the tests.
- **Make the agent's work visible.** Posting every step to the dashboard is how I found the skipped claim history and the credit error.
- **An agent only knows what you give it.** The pilot works from the policy wording alone, and most of the decisions I'd question are settled by the claims manual: a sunglasses theft by a monkey referred for a police report, a duplicate claim declined rather than sent to investigations, and four shirts counted as one item.
- **One run isn't a measurement.** Between two runs with the same model and data, CLM-1023 and CLM-1025 swapped decisions, while the totals stayed at 15, 6 and 4.
- **Check the reasons, not just the amounts.** One claim paid the right amount with a muddled reason, and payouts under $1,000 go out with no human check.
- **My job was to direct and question.** The plan with success criteria made the build easy to review, and the interesting work was judging the agent's decisions.
