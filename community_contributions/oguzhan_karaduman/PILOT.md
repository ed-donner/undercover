# UnderCover Claims Pilot — Oguzhan Karaduman

- **Repo**: https://github.com/okaraduman/undercover
- **Branch**: https://github.com/okaraduman/undercover/tree/week1day3-oguzhan
- **Build plan**: [`docs/PLAN.md`](https://github.com/okaraduman/undercover/blob/week1day3-oguzhan/docs/PLAN.md)
- **Status and how to run it**: [`docs/STATUS.md`](https://github.com/okaraduman/undercover/blob/week1day3-oguzhan/docs/STATUS.md)

## What I built

The Week 1 Day 3 pilot for UnderCover Travel Insurance, from `docs/SPEC.md`, planned first and then built in six phases. Each phase ended with every check passing, its criteria ticked, `docs/STATUS.md` updated and a commit.

| Phase | Commit | What it added |
|---|---|---|
| 1 | The database, the seed and the read API | SQLite seeded from `data/`, read operations for claims, policies, customers and handlers |
| 2 | The claim workflow and the payout rule | `start_claim`, `add_step`, `list_steps`, `decide_claim`, `pay_claim`, `sign_off_claim` |
| 3 | The UnderCover Agent | `create_agent` on OpenRouter, five tools, the `uv run -m agent` command line |
| 4 | The dashboard, the queue and the instructions | Brand, queue page, instructions page, Playwright on its own servers |
| 5 | The claim page | Claim in full, decision, payment, live agent steps, handler sign-off |
| 6 | The real run, and fixes from it | The whole queue on the real model, with the fixes that turned up |

### Backend (`backend/`)
- FastAPI on SQLite using the standard library's `sqlite3`, no ORM. The database is seeded from `data/` on first start, and `uv run -m backend.seed` resets it.
- The backend owns the claim's state: `waiting`, `in_progress`, `awaiting_sign_off`, `decided`. Each move is an `UPDATE ... WHERE status = <the state it needs>`, so a claim can't be started or decided twice.
- **The $1,000 rule lives in the backend.** `pay_claim` returns 403 for a payout over $1,000 without a handler's sign-off, and refuses any amount other than the approved payout. Exactly $1,000.00 pays straight away.
- `GET /api/instructions` serves the agent's instructions with the policy wording appended. The dashboard shows the same text.
- Customers' contact details never leave the database, and nothing in `data/evals/` or `data/security/` is loaded.

### Agent (`agent/`)
- LangChain's `create_agent` on OpenRouter, `openai/gpt-6-luna` at low reasoning, or the model in `MODEL_NAME`.
- Reaches everything through the API only. Its tools are `get_claim`, `get_policy`, `get_customer`, `decide_claim` and `pay_claim`. When the backend refuses something, the tool returns the refusal to the model as text instead of crashing the run.
- The entry point, not the model, starts the claim and records every tool call, tool result and message as a step, so those always happen.
- `uv run -m agent` works every waiting claim in queue order; `uv run -m agent CLM-1001` works one.

### Dashboard (`dashboard/`)
- React and `react-router`, in the brand's fonts and colors, with light and dark modes that follow the system.
- Queue page with a count for each state, refreshing every two seconds.
- Claim page with the story, items, documents, policy, claim history, the decision with its reasons, the payment, and the agent's steps as a timeline, refreshing every second. An approval over $1,000 shows a handler picker and a Sign off button.
- Read-only instructions page.

### Checks
- Python: ruff, pyright and pytest with a stub model, coverage of 80% or more.
- TypeScript: prettier, eslint, tsc and vitest with a stubbed `fetch`, coverage of 80% or more.
- Playwright: the queue, a claim's page (the agent's steps arriving live, and a sign-off) and the instructions. The tests start their own freshly seeded backend on port 8010 and dashboard on port 5174, so they never touch the `npm run dev` queue.
- `npm run check` runs all of it.

## Key takeaways

1. **Enforce business rules in code, not in the prompt.** The prompt tells the agent not to pay over $1,000, but the 403 in `pay_claim` is what makes it true. The agent can't approve $900 and pay $1,500 either.
2. **Make impossible states impossible.** In the real run the agent approved CLM-1013 for $0.00 by mistake, then was refused when it tried to decline, because a decision is final. The fix was in the backend: an approval with no payout is now refused, as a decline or referral with one already was. CLM-1013 was reset and the agent declined it on the second run.
3. **Only a real run finds some bugs.** Stub-model tests proved the plumbing, but the real run showed the agent recording its payment and final message *after* the decision, which the claim page had stopped polling for. The page now keeps polling its steps, with regression tests.
4. **Return refusals to the model as text.** The model sees why it was refused and carries on, and the run finishes cleanly.
5. **Put the policy wording in the system prompt.** The agent always has it, and the long part of the prompt is the same for every claim, so the provider can cache it and later claims cost less.
6. **Keep the model's job small.** It chooses what to read and what to decide. Starting the claim, recording steps and enforcing the limit are code.
7. **Give end-to-end tests their own servers and database.** Running checks never disturbs the queue you're watching in `npm run dev`. Ignoring `dashboard/coverage/` in Vite's watcher stopped checks from reloading an open dashboard.
8. **Flaky tests have causes.** Tools the model calls together run at once, so their results can arrive in either order. The agent test now allows for that instead of failing now and then.
9. **Environment surprises happen.** Docker Desktop held port 8001 on my machine, so the end-to-end backend uses 8010. A catch on httpx's error didn't work in tests because the FastAPI test client is built on `httpx2`, so `run()` raises its own `Refused` with the backend's reason and the command line exits with code 1.

## Known limits

- A claim left in progress by a crashed run stays there until the next seed.
- The agent's decisions haven't been scored against the handlers' decisions in `data/evals/`.
- Not in the pilot: the claims manual, sign-in, real payments and messages to customers.
