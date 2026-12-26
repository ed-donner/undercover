# UnderCover pilot: Gokul Kulkarni

My pilot build of UnderCover, following the plan in [PLAN.md](PLAN.md), plus a second plan for insights in [PLAN_INSIGHTS.md](PLAN_INSIGHTS.md).

**Code:** https://github.com/gokul-kulkarni/undercover/tree/week1day3-gpk

![The claims queue](undercover-queue.png)
![A claim waiting for sign-off](undercover-claim-CLM-1008.png)

## What I built

1. The pilot in six phases: backend records and read API, decisions and the sign-off rule, the agent, the dashboard, run and sign-off, and a real-model check
2. Insights, which I asked for after seeing the pilot: a claim status bar at the top and a token economics bar fixed to the bottom
3. A design pass with Impeccable: I wrote [PRODUCT.md](PRODUCT.md) with its `init`, ran an audit ([IMPECCABLE_AUDIT.md](IMPECCABLE_AUDIT.md)), then fixed what it found with `adapt`, `layout`, `colorize` and `harden`

## Results

All 25 claims in the queue are worked: 15 approved, 4 declined and 6 referred. $4,107.00 is paid and $8,193.00 is waiting for a handler's sign-off on 4 claims. The agent averages about 14,000 tokens and $0.0005 per claim.

`npm run check` passes: 59 Python tests, 42 dashboard tests and 23 Playwright tests. I have not scored the decisions against the handlers' answers yet.

## Takeaways

- **The rule on money lives in the backend.** Payouts over $1,000 wait for a handler, and `pay_claim` returns 409 until they sign off, so the agent cannot get around it.
- **Rate limits are a real failure.** A new OpenRouter account allows about 20 requests a minute. A 429 aborted my first queue run and left a claim stuck in progress. I added retries with waits, and the CLI now carries on past a failed claim and lists it at the end.
- **Brand and accessibility can conflict.** `docs/BRAND.md` puts white text on Cerulean, which is 3.96:1, under the AA 4.5:1 I was asked to meet. I used a darker Cerulean for chips with white text and recorded the change in PRODUCT.md for the customer to confirm.
- **Show the agent's steps.** Seeing every tool call on the claim page made the decisions easy to check.
