# UnderCover Claims Pilot: raphaelvn

- **Branch**: `week1day3-rapha` (not pushed to a fork yet)
- **Build plan**: [PLAN.md](./PLAN.md)

## What I built

I built the Week 1 Day 3 claims pilot from `docs/SPEC.md` in six phases, one commit each. Every Python, TypeScript and Playwright check passes.

### Backend (`backend/`)
- FastAPI on SQLite through Python's built-in `sqlite3`, with no ORM. On startup it seeds an empty database from `data/`: 25 claims, policies, customers, plans, handlers and the policy wording. It never reads `data/evals/`, `data/security/` or `data/knowledge.json`, and a test checks that no code in `backend/` or `agent/` refers to `evals`.
- Every operation has an `operation_id`, a one-line docstring, Pydantic request and response models, and no optional inputs.
- Four claim states: `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. A referral counts as decided. Payment is tracked separately from the state.
- Deciding and paying are separate operations. `pay_claim` checks the amount against the approved payout. For a payout over $1,000 (the limit in `data/company.json`) it returns `403` until a handler who is allowed to approve over the limit signs off. The sign-off makes the payment.
- `uv run -m backend.seed` rebuilds the database from `data/`.

### Agent (`agent/`)
- LangChain `create_agent` on OpenRouter: `openai/gpt-6-luna` with low reasoning effort, or the model in `MODEL_NAME`.
- Five tools, each one call to the backend's API: `get_claim`, `get_policy`, `get_claim_history`, `decide_claim` and `pay_claim`. The tools that act on a claim are tied to the claim being worked, so the agent can't decide or pay a different one.
- The system prompt is built from the backend's instructions and the policy wording. Every tool call, result and message is recorded as a step, so the dashboard shows the work as it happens.
- When the backend refuses a call, the tool returns the refusal to the model as text instead of crashing. That's how the agent learns a large payment is waiting for sign-off.
- `uv run -m agent` works every waiting claim in queue order. `uv run -m agent CLM-1001` works one claim. A claim that's already decided is refused without calling the model.

### Dashboard (`dashboard/`)
- React with hash routes, in the UnderCover brand: Instrument Sans, JetBrains Mono for ids and amounts, and light and dark modes from the system setting.
- Queue (`#/`): a count for each state and every claim in queue order, refreshing every 3 seconds.
- Claim (`#/claims/CLM-1001`): the story, items and documents, the policy and plan limits, the claim history, the decision with its reasons and policy section, and the payment. The agent's steps refresh every second while the claim is being worked. A claim waiting for sign-off shows a handler picker and a Sign off button.
- Instructions (`#/instructions`): the agent's instructions and the policy wording, read only.

### Verification
- Python (`ruff`, `pyright`, `pytest` with a stub model): 56 tests passing, 99% coverage.
- TypeScript (`prettier`, `eslint`, `tsc`, `vitest`): 27 tests passing, 99% statement coverage.
- End to end (Playwright): 5 tests. They cover the queue, live steps, a decline, the $1,000 payment block with a handler's sign-off, and the instructions page. They run their own backend on port 8001 and their own dashboard on port 5174, with a freshly seeded database, so they never touch the dev data.
- Not run yet: the agent over the whole queue. GPT-6 Luna stopped with OpenRouter's 402 (not enough credits), and the free model's daily allowance is too small for 25 claims. Single claims worked end to end with `MODEL_NAME=openrouter/free`.

## Key takeaways

1. **The backend owns every rule.** The agent only reasons. It can read and act only through the API, so the $1,000 sign-off holds even when the agent calls `pay_claim` straight after approving a large claim.
2. **Playing the agent by hand is a cheap way to test the workflow.** I worked CLM-1001 and CLM-1002 myself through the API (start, steps, decide, pay), with no model calls. That exercised every state change and the dashboard's live steps for free. The end-to-end tests use the same approach.
3. **The wording leaves judgment calls.** On CLM-1002 (a lost bag), two items had no receipts. Section 5 asks for the carrier's report, not receipts, so on the wording alone they stay in, and the payout is $580. Without those two items it would be $400. These are the cases to compare with the handlers' decisions when the evals arrive.
4. **Plan for model cost and limits before a batch run.** Each claim takes several model calls, so a 25-claim run needs credits or a model with enough allowance. A run that stops partway leaves its claim in progress, and running `uv run -m agent CLM-…` again picks it up.
