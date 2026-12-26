# UnderCover pilot — Week 1 Day 3

My build of the UnderCover travel-insurance claims pilot.

- **GitHub project:** [http://github.com/gnani4444/insurance_claims_agent/](http://github.com/gnani4444/insurance_claims_agent/)
- **Plan:** [PLAN.md](PLAN.md)

## What I built

- A FastAPI and SQLite backend for the claims queue, claim details, workflow state, decisions, activity, handler sign-off and simulated payments.
- An UnderCover Agent that reads claim context and instructions through the backend API, then approves, declines or refers a claim with a payout, explanation, policy reference and follow-up question when needed.
- A React, Vite and TypeScript dashboard showing the queue, claim details, step-by-step agent activity, decision reasons and read-only instructions.
- A separate evaluator for comparing recorded decisions and payouts with the queue answer key without exposing that key to the agent.

## High-level changes to the project documents

### `docs/BRAND.md`

- Added an explicit goal for the project to feel very professional.
- Changed the headings and body font from **Instrument Sans** to **Neue Helvetica**.
- Changed the primary color from **Sea Green `#06D6A0`** to **Green `#b5f777`**.
- Kept Instrument Serif for accents, JetBrains Mono for code, numbers and identifiers, and the existing supporting colors and surface guidance.

### `docs/SPEC.md`

- Added a requirement for the agent to provide a **follow-up question when data is missing** for a rejected/declined or referred claim.
- The follow-up is recorded for the claims handler; the pilot does not send messages to customers.

## Key takeaways

- **Different models can produce very different results.** In my runs, changing the model changed much more than the wording: decisions, payout calculations, policy references and follow-up questions could vary substantially. Model choice therefore needs to be evaluated on the same claims, with the same instructions and checks, rather than assumed to give equivalent answers.
- **Checks turn “it works” into evidence.** `npm run check` brings together Python formatting, linting, type checks and tests, dashboard formatting, linting, strict TypeScript checks and tests, and Playwright end-to-end tests. The tests use stub models, so they are deterministic and do not spend money on live model calls. Particular attention went to queue behavior, decision recording, the payment gate and the dashboard workflow.
- **Multiple small commits make the work easier to understand and safer to change.** Committing each checked phase creates a readable history of what changed and why. It is much easier to review a focused commit, revert a problematic change, or return to a known-good point than to untangle one large commit.
- **Important rules belong in the backend, not only in the prompt.** A payout over $1,000 requires handler sign-off, and the backend blocks payment until that sign-off exists—even if the agent tries to pay early. Payments in the pilot are simulated; no real payment is sent.
- **Keep evaluation answers separate from the agent.** The agent does not see `data/evals/`. A separate evaluator compares the recorded decisions and payouts afterward, which helps prevent answer leakage and makes the evaluation more meaningful.
- **Observability matters as much as the final decision.** Seeing each claim’s state, agent activity, reasons, policy citation, payout and follow-up question makes it easier to debug a run and understand why the agent reached its outcome.
- **Documentation is part of the implementation.** The spec, brand guidance, plan and status document keep the requirements, design and verified progress aligned. A requirement change should be reflected in the code, tests and documentation together.
- **A simple, phased build is easier to learn from.** Starting with the backend, then the agent, payment controls, dashboard and evaluation made each piece testable before adding the next layer.

## Commands used

```text
npm run dev
uv run -m agent
uv run -m agent CLM-1001
uv run -m agent.evaluate
npm run check
```
