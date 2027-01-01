# Plan: the claims pilot

Built from `docs/SPEC.md`, `TECH_STACK.md`, `CODE_STANDARDS.md`, `PROCESS.md` and `BRAND.md`, starting from the hello-world skeleton in `docs/STATUS.md`. No code is written until you ask for the implementation.

## What we're building

The backend holds the claims, policies, customers and policy wording, records the agent's decisions and steps, and enforces the $1,000 sign-off rule. The agent works a claim only through the backend's API. The dashboard shows the queue, each claim, the agent's steps as it works, and the agent's instructions.

## Decisions I made, for you to check

- **Claim states** are `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. A refer or decline goes straight to `decided`. An approve over $1,000 goes to `awaiting_sign_off`. Any other approve is paid by the agent and goes to `decided`.
- **The sign-off rule lives in the backend, not the agent.** `pay_claim(claim_id, amount)` returns a 409 error when the claim's payout is over the limit and no handler has signed off, or when the amount differs from the approved payout. The agent gets a `pay_claim` tool, so the block is tested against an agent that tries to pay.
- **Sign-off** is one operation that takes a `handler_id`. It records the handler, then makes the same payment through the same checks. There is no sign-in, so the dashboard offers a handler picker from `handlers.json`.
- **Payments are recorded rows, not real payments.**
- **The agent's instructions are served by the backend** (`GET /api/instructions`), kept in `backend/instructions.md`. This satisfies "the agent reaches its instructions only through the API" and gives the dashboard its read-only view. The agent fetches them at the start of each run.
- **Policy wording**: the full `data/policy_wording.md` (7.5K), served by the backend and put in the prompt. The claims manual is left out, as the spec says.
- **Steps**: the agent posts each tool call, tool result and final message to the backend through a LangChain callback. The dashboard polls every 2 seconds. I chose polling over streaming to keep it simple.
- **The agent never sees `data/evals/`.** The backend seed loads only the files listed in `data/README.md` under "The insurer's systems", never `evals/` or `security/`. I won't open `data/evals/` while building.
- **API rules**: every operation has an `operation_id`, a one-line docstring and no optional inputs (no optional query parameters, no defaulted body fields).
- **Database**: SQLite at `backend/undercover.db`, git-ignored, created and seeded on startup when empty. `uv run -m backend.seed --reset` rebuilds it.
- **Brand**: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts, the Sea Green, Marigold, Coral, Cerulean and Raspberry palette, light and dark mode following the system setting.

## Phase 1: Backend data and read API

Build: the SQLite schema, the seed from `data/`, and read-only operations: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `get_plan`, `list_handlers`, `get_policy_wording`, `get_instructions`.

- [x] `uv run pytest backend` passes and shows 80% or more coverage on `backend/`.
- [x] Starting the backend on an empty database seeds 25 claims, 50 policies, 49 customers, 3 plans and 3 handlers. A test counts the rows.
- [x] A test shows the seed reads no file under `data/evals/` or `data/security/`, and the queue has no claim with id `CLM-1901`.
- [x] `curl localhost:8000/api/claims` returns 25 claims, all `waiting`, in queue order.
- [x] `curl localhost:8000/api/claims/CLM-1001` returns the story, items, amount claimed and documents.
- [x] `curl localhost:8000/api/policy-wording` returns the contents of `data/policy_wording.md`.
- [x] A test walks `app.openapi()` and fails if any operation lacks an `operation_id` or a one-line docstring, or has an optional input.
- [x] Unknown ids return 404 with a clear message, tested.

## Phase 2: Decisions, payments and the sign-off rule

Build: `start_claim`, `record_decision`, `add_step`, `list_steps`, `pay_claim`, `sign_off_claim`, and the state transitions.

- [x] A test shows a claim moves `waiting` to `in_progress` on `start_claim`, and a second start returns 409.
- [x] `record_decision` takes the decision (`approve`, `decline` or `refer`), the payout, an explanation and the policy section, with no optional fields. A test rejects an unknown decision, a payout above zero on a decline or refer, and a zero payout on an approve.
- [x] A test shows an approve of $1,000.00 or less, then `pay_claim` with the same amount, leaves the claim `decided` with one payment.
- [x] A test shows an approve of $1,000.01 or more leaves the claim `awaiting_sign_off`, and `pay_claim` returns 409 with no payment recorded.
- [x] A test shows `pay_claim` with an amount different from the payout returns 409.
- [x] A test shows `sign_off_claim` with a handler who can approve over the limit records the handler, creates exactly one payment and sets the claim `decided`. An unknown handler returns 404.
- [x] A test shows paying the same claim twice returns 409.
- [x] Steps are stored in order and `list_steps` returns them, tested.
- [x] Every earlier criterion still passes, and coverage on `backend/` is 80% or more.

## Phase 3: The agent

Build: the agent's tools (one per backend operation it needs), the prompt from the backend's instructions plus the policy wording, the step-logging callback, `run(claim_id, thread_id)`, and the command line.

- [x] The agent's tools call `httpx` against the backend only. A test greps `agent/` for `data/`, `sqlite` and `evals` and finds none outside the tests.
- [x] `run(claim_id, thread_id)` starts the claim, works it, records the decision and returns the final reply. A test with a stub model that approves $120.00 ends with the claim `decided` and paid.
- [x] A test with a stub model that approves $1,250.00 and then calls `pay_claim` ends with the claim `awaiting_sign_off`, no payment, and the blocked call recorded as a step.
- [x] A stub-model test shows every tool call and result appears as a step in `list_steps`.
- [x] `uv run -m agent CLM-1001` works that one claim, and `uv run -m agent` works every waiting claim in queue order. Tested by running the entry function with a stub model against the test backend.
- [x] No test calls a real model, and `uv run pytest` passes with 80% or more coverage on `agent/`.
- [x] With the real key in `.env`, `uv run -m agent CLM-1001` prints a decision and the claim in the database has that decision, the payout, a two or three sentence explanation and a policy section. I'll show the output.

## Phase 4: Dashboard queue and claim page

Build: a typed API client, the queue page, and the claim page with the customer, policy, items, documents and decision.

- [x] `npm run check:ts` passes with 80% or more coverage, strict mode, no `any`.
- [x] Vitest tests show the queue lists every claim with its state, and the claim page shows the story, items, documents, the decision, the payout in dollars such as `$1,250.00` and the reasons.
- [x] In the browser (Playwright MCP): `localhost:5173` shows 25 claims, each with its state, and a screenshot is saved to `e2e/test-results/`.
- [x] In the browser, clicking CLM-1001 opens its page with the full claim, and a decided claim shows its decision and reasons.
- [x] The backend-up check from the skeleton still shows on the page, or the e2e test is updated to the new page.

## Phase 5: Live steps, instructions and sign-off

Build: a steps panel on the claim page that polls while the claim is `in_progress`, a read-only instructions page, and the sign-off control with the handler picker.

- [x] A Vitest test shows new steps appear in order as the polled data changes, and polling stops when the claim is no longer `in_progress`.
- [x] In the browser, running `uv run -m agent CLM-1001` shows steps arriving on the open claim page without a reload.
- [x] The instructions page shows the text from `GET /api/instructions` with no editing control, checked in the browser.
- [x] A claim in `awaiting_sign_off` shows a sign-off button and handler picker, and a test shows clicking it moves the claim to `decided` with a payment.
- [x] The sign-off button does not appear on claims in any other state, tested.

## Phase 6: Brand, end-to-end tests and docs

Build: the Brand fonts and colors, light and dark mode, the Playwright tests and the documents.

- [x] In the browser, the fonts are Instrument Sans for text, JetBrains Mono for ids and amounts, and the state colors follow Sea Green, Marigold, Coral then Cerulean. Screenshots in light and dark mode are saved.
- [x] No borders on one edge of a panel, no top lines and no gradient fills, checked by searching the CSS.
- [x] Playwright tests seed a fresh database, run a stub-model agent through a small test-only entry point, and show: the queue lists 25 claims; an approved claim under the limit shows `decided` and a payment; a claim over the limit shows `awaiting_sign_off` and, after sign-off in the browser, `decided`.
- [x] `docs/STATUS.md` lists what's built, how to run it, `npm run dev`, `uv run -m agent` and `uv run -m agent CLM-1001`, and how to reset the database. A short `README.md` section matches.
- [x] `npm run check` passes: ruff, pyright, pytest with 80% coverage, ESLint, Prettier, tsc, vitest with 80% coverage and Playwright. I'll report the output.
- [x] No threshold lowered, no rule disabled, no file excluded, no `--no-verify`.

## Risks

- **Payout arithmetic**: the agent works out deductibles, per-item limits and waiting periods itself, and a low-effort model may slip. I will not add a calculator tool unless you ask, because the spec asks the agent to work it out. Scoring against the handlers' decisions comes later.
- **The sign-off test uses a stub model** that tries to pay, so it proves the backend blocks the payment, not that a real model behaves.
- **The skeleton's `check_backend` tool** is replaced by the real tools.

## Questions

1. Should an approve at exactly $1,000.00 be paid directly? I read "over $1,000" as strictly more than the limit, and the plan follows that.
2. Is polling every 2 seconds fine for the steps view, or do you want streaming?

Once you've reviewed this, ask me to implement the plan for the pilot.
