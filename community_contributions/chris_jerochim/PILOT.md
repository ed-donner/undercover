# My UnderCover pilot (Week 1 Day 3)

My build is on my fork: [cjerochim/undercover, branch chris_jerochim](https://github.com/cjerochim/undercover/tree/chris_jerochim). The plan I worked from is [docs/PLAN.md](https://github.com/cjerochim/undercover/blob/chris_jerochim/docs/PLAN.md) on that branch.

## What I did

I had my coding agent plan the pilot from `docs/SPEC.md`, reviewed the plan, then had it build in six phases, one commit each:

1. The records and the read API
2. The claim workflow and the payment rule
3. The UnderCover Agent, which reaches everything through the API
4. The dashboard's queue and the agent's instructions
5. The claim page, live steps and sign-off
6. End-to-end tests on their own servers and database

Two changes came out of my review of the plan:

- Every route is versioned under `/api/v1`.
- Every write is safe to repeat. The claim id is the key for decisions and payments, so the same request returns the same result and a different one gets a 409. A test races two payments for the same claim to show it's only paid once.

After the build I redesigned the dashboard ("Quiet Ledger"): one font, warm neutrals, blue only for what waits on a handler, rows that open in place, and a drawer for each of the agent's tool calls. Along the way I found four of the five status chips were under 4.5:1 contrast, so end-to-end tests now measure contrast in light and dark mode.

## How it did

I ran five claims live on Luna at low effort:

- CLM-1001 approved at $420.00 and paid
- CLM-1005 approved at $243.00 and paid
- CLM-1003 approved at $3,750.00 and held for a handler's sign-off
- CLM-1012 and CLM-1016 declined

I haven't scored it against the handlers' decisions yet; that comes with the evaluations in Week 2.

## My takeaways

- **Live runs find what stub tests can't.** Every stub-model test passed, but the first live runs found two bugs. The model guessed a customer id from the claim numbering, was refused, and decided without reading the history. And an empty claim history reached the model as an empty message. Both were fixed in the tools: they take the claim id, and every result comes back as text.
- **Idempotency is cheap to ask for in the plan.** One question in the review became the claim id as the key, a 409 for a conflicting repeat and a race test. Adding it after the build would have touched every write.
- **Put the rules where the model can't reach them.** The $1,000 limit lives in the payment operation, not the prompt, so no instruction or mistake can pay an unsigned payout.
- **A run that stops partway can strand a claim.** If the agent approves a claim under $1,000 and stops before paying, nothing pays it. Durable state in Week 2 should fix that.
