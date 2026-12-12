# UnderCover Pilot: Teja Jampala

My Week 1 Day 3 pilot build of UnderCover, following the plan in [PLAN.md](PLAN.md). I built it with Claude Code from `docs/SPEC.md`.

**Code:** https://github.com/tejajampala/undercover/tree/week1day3-tejajampala

## What I built

1. **The backend's records:** SQLite seeded from `data/`, never from `data/evals/`, with read routes for the queue, claims, policies (with plan limits and add-ons), customers (with claim history), the policy wording and the handlers. `uv run -m backend.seed` resets the queue.
2. **Decisions, payments and sign-off:** the $1,000 rule lives in the backend. `pay_claim` refuses a payout over the limit with a 403 until a handler signs off, and `sign_off_claim` makes the payment.
3. **The UnderCover Agent:** `create_agent` with six thin tools over the API. It takes its instructions from `GET /api/instructions`. `run()` streams the agent and records every tool call, result and message as a step, so the model can't skip or fake the record of its work. `uv run -m agent` works the queue, and `uv run -m agent CLM-1001` works one claim.
4. **The dashboard's queue and instructions:** React in the brand's fonts and colors, light and dark, with counts by status and the instructions page, read only.
5. **The claim page:** the decision with its reason, policy section and payment, the agent's steps appearing as it works (polled every two seconds), and the sign-off for payouts over $1,000.
6. **End to end with the real model:** a run on CLM-1001 and CLM-1003, then `npm run check` in full.

## Choices worth noting

- **Rules in the backend, not the prompt.** The agent is told large payouts wait for sign-off, but the backend enforces it. In the live run the agent tried to pay CLM-1003's $3,750.00, and the payment was refused.
- **Tools return errors as text.** When the backend refuses something, the model reads why and can correct itself, with no exception handling in the tools.
- **No new dependencies.** Python's built-in `sqlite3` with JSON columns, and hash routes in place of a router library.
- **End-to-end tests on servers of their own.** Playwright starts a backend on port 8100 with a fresh database and a dashboard on port 5174, so the tests never change the claims in `npm run dev`. Vite 8 needs `--bypass-lock` to run a second dev server for the same project.

## Results

- 46 Python tests (98% coverage), 26 vitest tests (97%) and 5 Playwright tests, all passing.
- CLM-1001, a flight delay: approved and paid $420.00 under Section 3.
- CLM-1003, a broken wrist: approved for $3,750.00 ($3,800.00 less the Premium plan's $50 deductible), with the payment held for sign-off.

## What the live run caught

The stub-model tests passed, and the first run with the real model still found two problems:

- **The model guessed an id.** It called all its read tools in parallel and looked up a customer as `CLM-1001` before reading the claim. The lookup failed, and it decided without the claim history. The tool descriptions and instructions now say the claim comes first and supplies the policy and customer ids, and the rerun followed that order.
- **Escaped text in the steps.** Apostrophes showed as `’` until the steps were written as plain UTF-8.

Tests with a stub model check the plumbing, but only a real model shows how the agent actually uses its tools.
