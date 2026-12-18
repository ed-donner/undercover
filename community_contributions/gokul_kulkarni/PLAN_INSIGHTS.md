# Plan: claim status bar and token economics

Two additions to the pilot's dashboard, written from your request. No code is written until you ask for the implementation.

1. A status bar at the top that shows where the claims stand.
2. A token economics panel at the bottom left that shows what the agent costs.

## What I checked first

OpenRouter returns the real cost of every model call in the response, and LangChain passes it through. A test call with `usage: {include: true}` returned `usage_metadata` (input and output tokens) and `token_usage.cost` in dollars (`4.7e-06` for a 19-token call). So the panel can show actual spend from OpenRouter, with no price table of my own to keep up to date. With `openrouter/free` the cost is 0, which is also correct.

## Decisions I made, for you to check

- **Status bar contents**:
  - A count for each state (waiting, in progress, waiting for sign-off, decided) in the brand state colors, the same chips as the queue.
  - A segmented progress bar of the four states across all claims.
  - The decisions so far: approved, declined and referred.
  - Money: total paid, and total waiting for sign-off.
- **Token economics contents**: total tokens in and out, cost so far, claims worked, the average tokens and cost per claim, and an estimate to clear the queue (average cost per claim times the claims still waiting).
- **Where the numbers come from**:
  - The agent posts one usage row per model call to the backend, as it already does for steps. A new `usage` table holds them.
  - The backend adds up the totals. The dashboard only displays them.
  - Two new read operations serve them: `GET /api/summary` and `GET /api/usage`. One new write operation, `add_usage`, takes the thread, model, input tokens, output tokens and cost. All inputs are required, as the tech stack asks. When a response has no cost, the agent sends 0.
- **Existing databases keep working.** The schema uses `CREATE TABLE IF NOT EXISTS`, so the new table appears on the next start with no reset. Claims already worked have no usage rows, so they won't count in the economics until they are worked again.
- **Layout**:
  - The status bar sits at the top of every page, above the header, and stays in view while you scroll.
  - The token panel is fixed at the bottom left of every page, and a button collapses it to a small label so it never covers content on a narrow window.
  - Both are rounded panels with no outlines, with no gradient fills and no one-edge borders, as `docs/BRAND.md` asks. Numbers use JetBrains Mono. Both refresh every 3 seconds, like the queue.
- **Not included**: usage per claim on the claim page, and charts over time. Say if you want either.

## Phase 1: Backend usage and summary

Build: the `usage` table, `add_usage`, `get_summary` and `get_usage`.

- [x] `uv run pytest backend` passes with 80% or more coverage on `backend/`.
- [x] A test shows the new table is created on a database that already exists without it, and the existing claims and decisions are untouched.
- [x] `get_summary` returns the total claim count, a count for each of the four states (a state with no claims shows 0), a count for each decision, the total paid, and the total waiting for sign-off. A test walks one claim through approve, pay and sign-off and checks every number after each step.
- [x] `add_usage` stores a row for a known claim and returns 404 for an unknown one. It rejects negative tokens or cost with 422.
- [x] `get_usage` returns zeros on an empty table, and with three rows across two claims returns the right token totals, cost, claims worked, per-claim averages and the estimate for the claims still waiting. Tested with exact numbers.
- [x] The existing test that walks `app.openapi()` still passes for the three new operations: each has an `operation_id`, a one-line docstring and no optional input.
- [x] `curl localhost:8000/api/summary` and `/api/usage` return the documented shapes.

## Phase 2: The agent records its usage

Build: a callback that posts each model call's tokens, model name and cost, and the request for cost from OpenRouter.

- [x] `model()` asks OpenRouter to include cost in its responses. The existing model-name test still passes, and a test checks the setting.
- [x] A stub-model test where each scripted reply carries `usage_metadata` and a cost ends with one usage row per model call, with the right tokens, model and cost.
- [x] A stub reply with tokens but no cost is recorded with cost 0, tested.
- [x] A test shows the usage rows and the steps are both recorded for the same run, and that a claim blocked at the sign-off still records its usage.
- [x] No test calls a real model, and coverage on `agent/` stays at 80% or more.
- [x] With the real key, `uv run -m agent CLM-1008` leaves usage rows whose tokens and cost are above zero, and `curl localhost:8000/api/usage` shows totals equal to the sum of those rows. I'll show the output. If the free tier rate limit stops the run I'll say so.

## Phase 3: The status bar

Build: a `StatusBar` component with its own typed API call and polling.

- [x] `npm run check:ts` passes with 80% or more coverage, strict mode, no `any`.
- [x] Vitest tests show the bar renders the four counts, the progress segments in proportion, the three decision counts, and `$1,250.00` style money, from a stubbed summary.
- [x] A test shows a changed summary appears on the next poll, and that an API error shows a short message instead of stale numbers.
- [x] In the browser: the bar is at the top of the queue page, a claim page and the instructions page, and stays at the top when the queue is scrolled.
- [x] In the browser: running `uv run -m agent CLM-1009` moves the counts (waiting down, in progress up, then decided or waiting for sign-off) without a reload.
- [x] In the browser, in light and dark mode, the chips use Sea Green, Marigold, Coral and Cerulean in that order, and screenshots are saved to `e2e/test-results/`.

## Phase 4: The token economics panel

Build: a `TokenPanel` component fixed at the bottom left, with a collapse button.

- [x] Vitest tests show the panel renders tokens in and out, the cost, the claims worked, both averages and the estimate from a stubbed usage response. Small costs show enough digits to be useful, such as `$0.0123`, not `$0.01`.
- [x] A test shows the empty state, with no usage yet, reads as "No usage yet" and not as zeros that look like free runs.
- [x] A test shows the collapse button hides the numbers and the label stays, and clicking again restores them.
- [x] In the browser: the panel sits at the bottom left of the queue and claim pages, and does not hide the last rows of the queue when you scroll to the bottom.
- [x] In the browser, after running the agent on a claim, the numbers match `curl localhost:8000/api/usage`.
- [x] Light and dark mode screenshots are saved. No outlines, no gradients, JetBrains Mono for numbers.

## Phase 5: End-to-end tests and docs

Build: the Playwright tests, the stub service changes and the documents.

- [x] The e2e stub service's scripted replies carry token usage and a cost, so the panel has numbers to show.
- [x] A Playwright test shows the status bar counts before any agent run (25 waiting, 0 everything else), and after a stub run on a claim under the limit and one over it (decided 1, waiting for sign-off 1), then after the browser sign-off (decided 2).
- [x] A Playwright test shows the token panel says "No usage yet" before a run, then shows the stub's exact token totals and cost after it.
- [x] `docs/STATUS.md` describes the bar, the panel, the three new operations and how the cost is measured. The README section still matches.
- [x] `npm run check` passes: ruff, pyright, pytest with 80% coverage, ESLint, Prettier, tsc, vitest with 80% coverage and Playwright. I'll report the output.
- [x] No threshold lowered, no rule disabled, no file excluded, no `--no-verify`.

## Risks

- **Cost depends on OpenRouter.** If OpenRouter stops returning `cost` for a model, the panel would show 0 for it. The tokens would still be right. I'd rather show that than guess a price.
- **Retries.** If the client retries a rate-limited call, the failed attempts are not billed or recorded, so only completed calls are counted.
- **The estimate is rough.** Claims differ a lot in length, so average cost times the claims waiting is a guide, not a forecast. The panel says "about".

## Questions

1. Is the status bar content right, or do you want something different, such as the claim types or the oldest waiting claim?
2. Do you want the estimate to clear the queue in the economics panel, or only the totals and averages?
3. Should usage also show on each claim's page? It's a small addition if you do.

Once you've reviewed this, ask me to implement the plan for the insights.
