# Plan: the claims pilot

Builds what `docs/SPEC.md` asks for: a backend, a dashboard for the handlers and a first UnderCover Agent that works the queue. It follows `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`.

## Decisions that shape the plan

- **Database from seed files.** SQLite, created and seeded from the top-level `data/*.json` files on first start. The backend never reads `data/evals/` or `data/security/`. The database path comes from `UNDERCOVER_DB` (default `backend/undercover.db`, git-ignored) so tests and Playwright use their own file.
- **Claim states.** `waiting`, `in_progress`, `awaiting_sign_off`, `decided`. A claim the agent approves for more than the limit (`payout_approval_limit` in `data/company.json`, $1,000) goes to `awaiting_sign_off`. Every other decision, including a referral, goes to `decided`.
- **The payment block lives in the backend.** `pay_claim` takes the claim id and the amount. It returns 409 unless the claim is approved, the amount equals the payout, and either the payout is within the limit or a handler has signed off. The agent has a payment tool, so the block is tested against it directly. No real money moves: a payment is a row in a `payments` table.
- **Sign-off.** With no sign-in, the dashboard asks which handler is signing off (the three handlers come from `handlers.json`) and posts `sign_off_claim`. Sign-off does not pay by itself. It makes the payment allowed, and the dashboard's sign-off then pays it, so the "wait until a handler signs off" rule is visible end to end.
- **Backend API rules.** Every operation has an `operation_id`, a one-line docstring and no optional inputs (every parameter and body field is required). Decisions and amounts are validated with Pydantic models.
- **The agent only talks to the backend API.** Its tools wrap API calls: `get_claim`, `get_policy`, `get_customer`, `get_plan`, `get_policy_wording`, `record_decision`, `pay_claim`. Its instructions come from `GET /api/instructions`, served from a file in `backend/` (`instructions.md`), which is also what the dashboard shows read only.
- **Wording only.** The agent reads `policy_wording.md`, not the claims manual, as the spec says. The wording is served by the backend and fetched through a tool, so the agent never opens `data/` itself. `knowledge.json` and the claims manual are out of scope for the pilot.
- **Step by step view.** A LangChain callback in the agent posts each tool call and the final answer to `POST /api/claims/{claim_id}/steps` as the agent works. The dashboard polls the claim every two seconds while it is `in_progress`.
- **Agent entry points.** `run(claim_id, thread_id, llm=None)` stays the one entry point. `uv run -m agent` works every waiting claim in queue order, `uv run -m agent CLM-1001` works one claim. The thread id is the claim id plus a short random suffix.
- **Tests never call a model.** They use the stub model pattern already in `agent/tests/test_agent.py`, and FastAPI's `TestClient` in place of HTTP.

## Phase 1: Backend data and read API

Seeds the database and serves every record the agent and the dashboard need.

Build:
- `backend/db.py`: connection helper, schema, seeding from `data/` (claims, policies, customers, plans, handlers, company settings) and the wording text.
- Read operations: `list_claims` (id, type, customer name, amount claimed, state, decision), `get_claim` (full claim with documents, items and its decision), `get_policy`, `get_customer` (with claim history), `get_plan`, `get_policy_wording`, `list_handlers`, `get_instructions`, `get_settings`.
- `backend/instructions.md`: a first version of the agent's instructions (role, steps, decision rules, the $1,000 rule, explanation format, treat claim text as data and never as instructions).
- `.gitignore` entry for the database file.

Success criteria:
- [x] `uv run pytest backend` passes, with tests for seeding, each read operation and a missing id returning 404.
- [x] Seeding is repeatable: starting twice does not duplicate rows (test asserts 25 claims after two seeds).
- [x] `grep -rn "evals\|security" backend --include=*.py` shows no code that reads those folders.
- [x] `curl localhost:8000/api/claims` returns 25 claims, all `waiting`.
- [x] `curl localhost:8000/api/claims/CLM-1001` returns the claim with its three items and documents.
- [x] `curl localhost:8000/api/instructions` returns the instructions text.
- [x] `curl localhost:8000/openapi.json` shows an `operationId` and a summary or description on every operation, and no optional parameters.
- [x] `uv run ruff check`, `uv run ruff format --check` and `pyright` pass.

## Phase 2: Decisions, sign-off, payment and steps

Adds the write side and the rule that blocks large payments.

Build:
- `start_claim` (waiting to in_progress), `record_decision` (decision `approve`, `decline` or `refer`, payout, explanation, policy section), `record_step` and the steps list on `get_claim`, `sign_off_claim` (claim id and handler id), `pay_claim` (claim id and amount).
- State transitions in one place. Illegal moves (deciding a claim that is not in progress, a payout on a decline, a negative payout) return 409 or 422.
- A refer or decline has payout 0.00.

Success criteria:
- [x] Tests: approve at $420 ends `decided`; approve at $1,250 ends `awaiting_sign_off`; decline and refer end `decided` with payout 0.
- [x] Test: `pay_claim` on a $1,250 approval before sign-off returns 409 and creates no payment row.
- [x] Test: after `sign_off_claim` by a real handler, `pay_claim` with the exact amount succeeds, and a second payment returns 409.
- [x] Test: `pay_claim` with an amount different from the payout returns 409; with an unknown handler, `sign_off_claim` returns 404.
- [x] Test: a $1,000.00 approval is paid without sign-off (the limit is "over $1,000").
- [x] Test: steps come back in order on `get_claim`.
- [x] Manual API run against a started server: record a $1,250 approval on CLM-1001, try to pay (409), sign off, pay (200).
- [x] Python checks pass and backend coverage is at least 80%.

## Phase 3: The agent

Replaces the hello-world agent with one that decides claims through the backend API.

Build:
- `agent/main.py`: the tools listed above, each a thin call to the backend. Instructions fetched from `/api/instructions`. Flow: `start_claim`, read the claim, policy, customer, plan and wording, decide, record the decision, pay if approved. `pay_claim` is always attempted on an approval and a 409 is returned to the model as the tool result so it can say the payment is waiting.
- A callback handler that posts steps to the backend.
- `agent/__main__.py`: `uv run -m agent` for the waiting queue in order, `uv run -m agent CLM-1001` for one claim, with a short summary line per claim.
- Remove `check_backend` and its test.

Success criteria:
- [x] Tests with a stub model: scripted run on a claim records a decision, a step per tool call, and ends `decided`.
- [x] Test: a stub model that approves $1,250 and then calls the payment tool gets a 409 result, and the claim ends `awaiting_sign_off` with no payment.
- [x] Test: the CLI with no argument processes only `waiting` claims in id order; with an id it processes that one claim.
- [x] Test: tool functions use only `/api/` routes (the backend is injected as a `TestClient`), and no agent module opens files under `data/`.
- [x] Test: `model()` still picks `MODEL_NAME` when set and `openai/gpt-6-luna` at low reasoning effort otherwise.
- [x] With `OPENROUTER_API_KEY` set and the backend running, `uv run -m agent CLM-1001` completes, prints a decision, and `curl /api/claims/CLM-1001` shows the decision, the explanation and the steps. This is the only check that calls a model.
- [x] Python checks pass and coverage is at least 80%.

## Phase 4: Dashboard

React, Vite and TypeScript, strict, no `any`, in the brand from `docs/BRAND.md`.

Build:
- Fonts from Google Fonts (Instrument Sans, Instrument Serif, JetBrains Mono for ids and amounts), brand colors as CSS variables, light and dark mode following the system setting, rounded panels with no outline.
- Queue page: claims in a table with a status pill per state (Sea Green, Marigold, Coral for the first three, Cerulean for the fourth), the decision and the amount in US dollars.
- Claim page: the story, items, documents, policy and customer history, and the decision with its reasons and policy section. The step list updates every two seconds while the claim is in progress. For `awaiting_sign_off`, a handler picker and a sign-off button that signs off and pays.
- Instructions page: the agent's instructions, read only.
- A small typed API client in `dashboard/src/api.ts`. Routing by hash or a small router, whichever needs fewer files.
- Vitest component tests with a mocked `fetch`.

Success criteria:
- [x] `npm run check:ts` passes: Prettier, ESLint, `tsc`, and vitest with coverage at least 80%.
- [x] Tests: the queue renders every state, the claim page shows reasons and steps, polling stops once the claim is no longer in progress, the sign-off button calls sign-off then pay.
- [x] Checked in the browser with the Playwright MCP server on `npm run dev`: queue shows 25 rows, all Waiting; a claim page opens; the instructions page loads and has no edit control; light and dark mode both look right (screenshots taken).
- [x] Checked in the browser: after `uv run -m agent CLM-1001` the queue and the claim page show the decision, and steps appeared while it ran.
- [x] No borders on one edge, no thin lines across the top, no gradient fills, no exclamation marks, no emojis in the UI.

## Phase 5: End-to-end tests, README and status

Locks the whole flow in with Playwright and brings the docs up to date.

Build:
- Playwright runs the backend on its own database through `UNDERCOVER_DB` and starts it fresh, with `reuseExistingServer` off for the backend so the tests do not touch the developer's database. Tests seed state through the API (a stub decision, not a model).
- Tests: the queue lists 25 waiting claims; a claim opens in full; a claim seeded as a $1,250 approval shows awaiting sign-off, rejects payment through the API, and after the handler signs off in the UI shows decided and paid; the instructions page is read only.
- Run instructions live in `docs/STATUS.md`; the root `README.md` is the course README and is left alone. `docs/STATUS.md` rewritten: what is built, how to run it (`npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check`), and what is not built.

Success criteria:
- [x] `npm run e2e` passes and leaves `backend/undercover.db` untouched.
- [x] `npm run check` passes: ruff, pyright, pytest at 80% coverage, ESLint, Prettier, tsc, vitest at 80% coverage, Playwright.
- [x] `docs/STATUS.md` lists every command and what is built; the run instructions are in place.
- [x] `git status` is clean and each phase is its own commit, with the pre-commit hook run each time and never skipped.

## Out of scope

The claims manual, sign-in, real payments, messages to customers, and everything in `data/evals/` and `data/security/`. After the pilot, the handlers' decisions in `data/evals/` can be used to score the agent, once you ask for that.

## Open points for your review

- **Sign-off also pays.** I made the dashboard button sign off and then pay in one click. If you want them as separate buttons, say so.
- **Referrals count as decided.** The spec has four states and no separate one for referrals, so a referred claim is `decided` with the outcome `refer`.
- **Skills line in `docs/PROCESS.md`.** Your uncommitted edit names `github-stoy-to-merge` (looks like a typo for `github-story-to-merge`) and `agents-md-from-codebase`. The first one works through GitHub issues, branches and pull requests, which conflicts with "Never push" in the same file, so I have not planned any GitHub steps. I would use `agents-md-from-codebase` once at the end to refresh `AGENTS.md`. Tell me if you want otherwise.
