# The UnderCover pilot: Week 1 Day 3

My build of the claims pilot from `docs/SPEC.md`: a backend, the UnderCover Agent and a dashboard for the handlers. I directed Claude Code as the coding agent and followed `docs/PROCESS.md`: plan first, review, then build one phase at a time.

The work is in my fork, [letruongminh/undercover](https://github.com/letruongminh/undercover), on the branch [`week1day3-minh`](https://github.com/letruongminh/undercover/tree/week1day3-minh). The plan it followed is [`PLAN.md`](PLAN.md), next to this file, and what's built and how to run it is in [`docs/STATUS.md`](https://github.com/letruongminh/undercover/blob/week1day3-minh/docs/STATUS.md).

## What I did

1. **Asked for a plan.** "Please plan the pilot" produced the plan and no code: six phases, each with checkbox criteria the agent could verify itself, and 13 design choices with their reasons for me to review.
2. **Reviewed it and asked for the build.** "Please implement the plan for the pilot" built the phases in order. Each phase was checked against its criteria, ticked off in the plan and committed, so the branch has one commit per phase.
3. **Finished with a live run.** The last phase ran the agent on three claims with the real model, with the dashboard open, then reset the queue.

## What was built

- **Backend** (FastAPI, SQLite): seeded from `data/`, with 11 API operations. A claim moves through four states: waiting, in progress, waiting for sign-off and decided. A payment over $1,000 gets a 403 until a handler signs off.
- **Agent** (LangChain `create_agent` on OpenRouter): three tools, `get_claim`, `record_decision` and `pay_claim`. Its instructions come from the backend and end with the policy wording. It reports each step it takes back to the backend.
- **Dashboard** (React, Vite, TypeScript): the queue, a claim page with the decision, the agent's steps as they arrive and the sign-off, and the agent's instructions, read only.

## Results

`npm run check` passes: 42 Python tests at 99% coverage, 26 dashboard tests at 100% of statements, and 5 Playwright tests. No test calls a model.

The live run was on `openai/gpt-6-luna`. Each claim came back as the policy wording reads, on the first try:

| Claim | Decision | Outcome |
|---|---|---|
| CLM-1001 | Approve, $420.00, section 3 | Paid and decided |
| CLM-1013 | Decline, section 3 | Decided, no payment |
| CLM-1003 | Approve, $3,750.00, section 7 | Waited for sign-off, then paid once a handler signed off in the dashboard |

## My takeaways

- **A plan with checkable criteria is what makes the review possible.** I could push back on 13 named choices before any code existed, and "done" became a list of ticked boxes instead of a feeling.
- **Put the rule in the system, not in the prompt.** The $1,000 limit is enforced by the backend. In the live run the agent followed its instructions and never tried to pay the large claim, so the proof that the rule holds is the test where a stub model tries anyway and gets "Payment blocked".
- **Tests and a live run find different things.** A test caught a real bug, an empty error message when the backend refused a request. The live run caught what the tests couldn't: real model replies are longer than test text, and the claim page was folding the agent's own words out of sight.
- **Write down the expected answers before the agent runs.** The plan named what three claims should come back as, from reading the policy wording, without opening `data/evals/`. That gave a fair check of the agent that didn't leak the answer key.
- **Keep the tests away from the working data.** The end-to-end tests run their own servers and database, so `npm run check` never wipes a queue that real model calls paid for.

## Left open

- Working a claim that's already decided ends in a Python traceback. The last line is clear, but it looks like a crash.
- A handler can sign off a payout but can't overrule the agent.
- There's no scoring against the handlers' decisions yet.
