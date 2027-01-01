# UnderCover Claims Pilot — Ankit

- **Branch in fork**: https://github.com/Ankit8010/undercover/tree/week1day3-ankit
- **Build plan**: https://github.com/Ankit8010/undercover/blob/week1day3-ankit/docs/PLAN.md

## What I built

I planned the Week 1 Day 3 pilot in six phases in `docs/PLAN.md`, then built it in order with checks and a commit after each phase. The pilot is a FastAPI and SQLite backend, a React dashboard, and a LangChain agent that decides claims through the backend API.

### Backend (`backend/`)

- SQLite database seeded from `data/` with the 25 claims in queue order, policies, plans, customers, handlers and company settings. It never loads `data/evals/`, `data/security/` or the claims manual.
- Every API operation has an explicit `operation_id`, a one-line docstring and no optional inputs, checked by an OpenAPI contract test.
- Workflow operations for starting a claim, recording steps, recording a decision, paying and handler sign-off. Statuses are waiting, in progress, waiting for sign-off and decided.
- The $1,000 sign-off rule lives in the backend: an approval over the limit goes to waiting for sign-off, `POST /pay` returns 409 with a blocked-payment message and records it as a step, and a handler's sign-off releases the payment. Paying is a separate operation that takes the amount.
- The policy wording is served from `data/policy_wording.md`, and the agent's instructions are served read only from `backend/instructions.md`.

### Agent (`agent/`)

- LangChain `create_agent` on OpenRouter using `openai/gpt-6-luna` with low reasoning effort by default, or `MODEL_NAME` when set.
- One entry point, `run(claim_id, thread_id)`, and tools built for one claim so the model cannot work on a different one: read the claim, policy, customer history and policy wording, record a decision, and pay an approved claim.
- All data and instructions come from the backend API, never from local files.
- The CLI runs every waiting claim in queue order with `uv run -m agent`, or one claim with `uv run -m agent CLM-1001`.

### Dashboard (`dashboard/`)

- React, Vite and TypeScript in strict mode. Brand styling from `docs/BRAND.md` in light and dark mode, with Instrument Sans, Instrument Serif and JetBrains Mono.
- Queue page with live statuses and decisions, polled every two seconds.
- Claim page with the claim in full, items, documents, policy and plan limits, customer history, the agent's decision, reasons and relevant policy section, live steps, and a handler sign-off control for over-limit payouts.
- Read-only agent instructions page showing the same text the agent receives.

### Verification (`e2e/` and tests)

- Python: 39 tests, 98.84% coverage, ruff and pyright clean. Agent tests use a stub model and a temporary database.
- TypeScript: 32 tests, 98.17% statement coverage, Prettier, ESLint and tsc clean.
- Playwright: 7 tests on dedicated ports 8001 and 5174 with a fresh SQLite database, covering the queue, instructions, claim detail, live steps, an under-limit approval and payment, the blocked over-limit payment and browser sign-off, and decline and refer views.
- A real single-claim run with a free OpenRouter model was checked in the dashboard: Decided, Approve, $420.00, Section 3: Trip Delay, the explanation, the steps in order and Paid $420.00.
- The full-queue real-model run was blocked by the OpenRouter account, not the code: the paid model returned 402 with 0 account credits, and free models reached the daily limit of 50 requests. That criterion is left unticked in `docs/PLAN.md`.

## Key takeaways

1. **Put business rules in the backend, not only in the prompt.** The agent can approve a payout over $1,000 and still cannot pay it, because `POST /pay` blocks any payout over the limit without a handler's sign-off, whoever calls it.
2. **Test the agent with a stub model and test the workflow through the API.** Stub models keep tests fast and deterministic, and Playwright can simulate an agent run through the backend API so the live dashboard, blocked payment and sign-off are all checked without spending model calls.
3. **Real runs find bugs tests miss.** Free-model runs called read tools in parallel, and two concurrent step writes chose the same sequence number, causing a 500 from a UNIQUE constraint. The fix computes the sequence inside the single INSERT and guards database setup with a lock, with a concurrency test added.
4. **Keep one source of truth for instructions and data.** Serving the instructions from the backend means the dashboard shows exactly what the agent obeys, and keeping every read and write behind the API keeps the agent inside the same rules as the screens.
5. **Account and environment limits are part of verification.** OpenRouter free models have a daily request limit and a paid model needs credits; the paid model also hit a transient in-flight budget error. Separately, Chromium needed system libraries that this WSL install lacked, fixed with user-local libraries picked up by the Playwright config.
6. **Small phases with checkboxes and a commit after each phase keep a large build manageable.** Each phase ended with `npm run check` or the Python checks passing, a ticked plan and a commit, so failures stayed local to the change that caused them.
