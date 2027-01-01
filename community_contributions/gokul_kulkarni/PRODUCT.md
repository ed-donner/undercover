# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
The primary users are UnderCover Travel Insurance's three claims handlers (Dana Whitfield, Marcus Oyelaran and Priya Raman in the seed data). They work a queue of claims that used to be decided by hand, and their job is now to follow and check what the UnderCover Agent decided: read each claim in full, see the agent's decision and reasons, watch what it is doing while it works, and sign off any payout over $1,000.

The head of claims operations commissioned the pilot and is a secondary audience for the status bar and the token economics (cost and throughput), not for the day-to-day screens.

Everyone who opens the screens sees everything. There is no sign-in in the pilot.

## Product Purpose
UnderCover Travel Insurance sells three plans (Economy, Premium, First). The product is a claims platform: a backend, a dashboard for handlers, and the UnderCover Agent, which decides claims. The goal stated in the spec is to handle claims straight through, as accurately as the handlers do.

For each claim the agent reads the claim, the customer's policy and claim history, and the policy wording. It approves, declines or refers, works out the payout when it approves, and explains the decision in two or three sentences with the relevant section of the policy.

The dashboard exists so the team can see: the queue and where each claim stands (waiting, in progress, waiting for sign-off, decided); each claim in full with the agent's decision and reasons; what the agent is doing on a claim while it works, step by step; the agent's instructions, read only; and what the agent costs.

## Positioning
An AI agent decides claims end to end, and people gate the money. The backend, not the agent, blocks any payment over $1,000 until a handler signs off, even if the agent tries to pay, and every step the agent takes is visible. Cost and speed are shown but are not the claim being made.

## Operating Context
- Handlers work a queue of 25 seeded claims, each with the customer's story, the items claimed and supporting documents as text.
- Decisions follow the policy wording (`data/policy_wording.md`). The claims manual is deliberately out of scope for the pilot.
- The handlers' own decisions are the answer key in `data/evals/`. The agent must never see them, and design work must not surface them.
- Payouts over $1,000 wait in "Waiting for sign-off" until a handler signs off. A handler is picked from a list; there is no sign-in.
- The agent runs from the command line (`uv run -m agent`, or `uv run -m agent CLM-1001`) and the dashboard follows it by polling every few seconds.

## Capabilities and Constraints
- FastAPI and SQLite backend, a LangChain agent on OpenRouter, a React, Vite and TypeScript dashboard, and Playwright end-to-end tests.
- Amounts are in US dollars, such as $1,250.00. Model calls cost fractions of a cent, so small costs need extra digits.
- No real payments and no messages to customers in the pilot. Payments are recorded rows.
- Terminology: the agent is "the UnderCover Agent"; claim states are Waiting, In progress, Waiting for sign-off and Decided; decisions are Approved, Declined and Referred.
- Undecided: sign-in and roles, and how handlers will be notified that a claim needs sign-off.

## Brand Commitments
`docs/BRAND.md` is binding: Instrument Sans for headings and body, Instrument Serif for accents, JetBrains Mono for code, numbers and identifiers; Sea Green, Marigold, Coral, Cerulean and Raspberry with the stated text colors; light and dark surfaces with rounded panels and no outlines. Tone is plain business English in US spelling, with short labels, no jargon and no exclamation marks.

## Evidence on Hand
- Seed data in `data/`: 25 claims, 50 policies, 49 customers, 3 plans, 3 handlers, the policy wording and the claims manual.
- Real agent runs on the seed claims, with steps, decisions and token costs recorded in the local database.
- Not available, so never fabricate: customer testimonials, real customers, benchmarks of agent accuracy against the handlers, pricing, and any production or deployment claim.

## Product Principles
1. The agent decides; people gate the money. Nothing in the interface may imply the agent can pay a large claim by itself.
2. Show the work. A handler should be able to see why a claim was decided and what the agent did, without asking.
3. Say where a claim stands at a glance. State is the first thing a handler needs from any view.
4. Plain business words and real numbers. Report dollars and tokens as measured, and say "No usage yet" rather than showing zeros that look like free runs.
5. The pilot stays honest about its limits: no sign-in, no real payments, and no claim of accuracy until it has been measured against the handlers.

## Accessibility & Inclusion
WCAG AA is required: 4.5:1 text contrast for body text and keyboard access to every control. Resolved conflict: `docs/BRAND.md` pins white text on Cerulean (#118ab2), which measures 3.96:1, just under AA for small text. The dashboard keeps the brand hue but uses a darker Cerulean (#0f7b9e, 4.83:1 with white) wherever white text sits on it, such as the Decided chip. Error text on light surfaces uses a darker Raspberry (#d81342). `docs/BRAND.md` itself is unchanged and is the customer's document, so the customer should confirm this adjustment.
