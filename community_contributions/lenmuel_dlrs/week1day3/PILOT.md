# UnderCover Pilot

Repository: https://github.com/lvdlrs/undercover/tree/week1day3-lenmuel

My plan is in [PLAN.md](PLAN.md).

## What I did

I planned the pilot in six phases, then had the coding agent build and check each phase in turn, with a commit for each.

- **Backend** (FastAPI and SQLite): seeded from `data/`, with 14 operations. Claims move through `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`. `pay_claim` refuses a payout over $1,000 until a handler signs off, and the sign-off then releases the payment. `data/evals/` and the claims manual are never loaded.
- **Agent** (LangChain `create_agent` on OpenRouter): its instructions come from the backend, and its six tools only call the backend API. A callback posts every tool call to the claim's step log. `uv run -m agent` works every waiting claim in order and `uv run -m agent CLM-1001` works one.
- **Dashboard** (React, Vite, TypeScript): a queue with status tiles, paging and a rows-per-page choice; a claim page with the decision, the agent's steps as they happen, the policy and the sign-off form; and a read-only instructions page.
- **Checks**: 31 Python tests (99% coverage), 20 Vitest tests (100% of statements) and 6 Playwright tests. No test calls a model.

In a trial on the first eight claims, the agent approved seven and referred one. One approval, CLM-1003 at $3,750, waited for sign-off. I have not scored these against `data/evals/`.

## Takeaways

These are a first draft; I will add my own.

- **Put the rule where it cannot be skipped.** The $1,000 limit is enforced in the backend, and a test has the agent approve $1,250 and try to pay: the payment is refused and the claim waits for a handler. The prompt asks the agent not to pay, but the backend is what guarantees it.
- **Log the steps outside the model.** A callback records each tool call, so the dashboard shows what the agent really did rather than what it says it did.
- **Show the agent only what it needs.** It gets a customer's earlier claims, not their address, phone or date of birth.
- **A plan with checkable criteria makes review easy.** Each phase listed commands, API calls and pages to check, so I could tell what "done" meant before any code was written.
- **Stub models keep the tests honest and free.** Scripted replies test the whole run, including the blocked payment, without spending credit.
- **Small visual changes are cheap once the checks exist.** I restyled the dashboard several times, and the tests and browser checks caught what each change broke.

## Next

Score the agent against `data/evals/`, and add a way to release a claim left in progress by a crashed run.
