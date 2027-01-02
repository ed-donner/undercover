# UnderCover claims pilot — Boris Bega

Week 1, Day 3 · [My implementation](https://github.com/ssect0id/undercover_fde/tree/week1day-bb) · [Build plan](PLAN.md) · [Pilot brief](../../docs/SPEC.md)

At the end of a full queue run, only four claims were waiting for
payment sign-off. Those four accounted for **69% of the approved amount**.
If I were handing this queue to a claims manager, I’d show the dollar amount
next to the count. Four cases look very different when they represent $8,143.00.

## What I built

I used Codex to build the pilot in six phases. A FastAPI backend stores the
queue in SQLite. A command-line runner gets the claim, evidence, policy,
customer history, policy wording and agent instructions through the API.
The React dashboard lets a handler follow the review, inspect the decision
and calculation, and sign off on payments above $1,000.00.

I gave the LangChain model one tool, `decide`. The runner reads the saved
decision before requesting payment. The backend checks the exact amount,
whether a handler has signed off when required, and whether the claim has
already been paid. The model has no way to sign off.

## One run of 25 claims

I saved a SQLite snapshot before resetting the queue. The event log spans
81 seconds from the first review to the last recorded action.

| Outcome | Claims | Approved amount |
| --- | ---: | ---: |
| Approved with a simulated payment | 13 | $3,643.50 |
| Approved and waiting for sign-off | 4 | $8,143.00 |
| Declined | 6 | — |
| Referred for further review | 2 | — |
| **Total** | **25** | **$11,786.50** |

**19 of 25 claims (76%) finished without a handler.** I counted the 13
simulated payments and six declines. The other six claims needed someone
to authorize a payment or review the case.

## The failure that changed my design

What should happen if the agent saves an approval and then the payment
request times out? My first implementation tried to return the claim to
the queue. The backend rejected that request because a decision already
existed. The second error hid the original timeout.

I changed the recovery logic to check what the backend had saved. Before
a decision, a failed review can go back into the queue. After approval,
rerunning the claim picks up at payment. If the backend recorded the
payment but the response was lost, the runner leaves it alone.

I tested both failures, plus two simultaneous attempts to pay the same
claim. Only one payment succeeded. I also checked the boundary directly
through the API. A payment of $1,000.00 went through, while $1,000.01
without sign-off returned HTTP 409.

## Two additions after the pilot

- **Repeatable runs.** I added `uv run -m backend.db reset` to return the
  queue to its original order and clear the results. It saves a verified
  backup first. I can restore an earlier run to investigate a decision.
- **Customer email drafts.** A handler can edit and copy a status update
  from the claim page. The template leaves out internal notes and never
  describes a simulated payment as money sent. The app sends no email.

## What I still want to measure

The pilot passed `npm run check` with 32 Python tests, six dashboard tests
and four Playwright workflows. These tests use scripted models to exercise
the workflow and payment rules.

I haven’t compared the decisions and payouts with the handlers’ answers.
I’d start with the six declines. A wrongful decline would still count as
a case finished automatically, even though it would leave a customer
without a payment they were entitled to.
