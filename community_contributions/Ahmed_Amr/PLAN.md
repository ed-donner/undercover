# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: the claims queue, the UnderCover Agent that works it, and the dashboard the team uses to see it. It follows `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/BRAND.md`.

## What we're building, in plain terms

1. **A backend** that holds the claims, policies, customers, plans and handlers from `data/`, and records what the agent does: its steps, its decisions, payments and sign-offs. It enforces the rules that must not be bypassed: the $1,000 sign-off and the rule that nothing is paid without it.
2. **The agent**, a LangChain agent that reads a claim through the backend's API, works out the decision from the policy wording, records it and explains it. It can try to pay. The backend decides whether the payment goes through.
3. **A queue runner** that works the open claims one at a time, streams each agent step to the backend, and moves each claim through its stages.
4. **A dashboard** with three screens: the queue (where each claim stands), a claim in full (the decision, its reasons, the agent's steps, and sign-off), and the agent's instructions (read only).
5. **Checks** for every part, and a Playwright test of the whole pilot.

The pilot is deliberately small. There is no sign-in, no real payments, no messages to customers, and the agent works from the policy wording alone, as the SPEC says.

## Choices I made (say if you want any changed)

- **Claim stages.** The data's `open` status becomes **waiting**. The four stages from the SPEC are: `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. A referred or declined claim is `decided`, with its decision shown.
- **Payments are records, not money.** "Paying" a claim stores a payment row in SQLite. Nothing leaves the system.
- **The agent's policy input is `data/policy_wording.md`** (version 2026.1), the full wording, since the README says it fits in a prompt. `policy_wording_short.md` is not used. The backend serves the wording at `GET /api/policy-wording`, and the agent reads it through the API, as `TECH_STACK.md` requires.
- **Not used in the pilot:** `data/claims_manual.md` (the SPEC leaves it out), `data/knowledge.json` (the news and places facts; the SPEC does not mention it, so I've left it out), and everything in `data/evals/` and `data/security/`. The seed reads only the named top-level files.
- **How the agent runs.** The pilot runs the queue from the command line, `npm run agent`, which works the open claims in order. The dashboard shows the progress live. A button in the dashboard to start the agent can come later if you want it.
- **Sign-off without sign-in.** The dashboard's sign-off form asks the handler to pick their name from the list in `handlers.json`. Only handlers with `can_approve_over_limit` can sign off. Nothing checks who is clicking, as the SPEC allows.
- **The database** is a SQLite file at the repo root, `undercover.db`, created from `data/` on first start. It's git-ignored. `npm run seed` rebuilds it from scratch.
- **The agent model** is `openai/gpt-6-luna` with low reasoning effort, or the model in `MODEL_NAME` if set. The tests use a stub model only.

## Backend API

Each operation has an `operation_id`, a one-line docstring, and no optional inputs.

| Method and path | Operation | Used by |
|---|---|---|
| `GET /api/claims` | `list_claims` | queue |
| `GET /api/claims/{claim_id}` | `get_claim` | agent, claim page |
| `GET /api/claims/{claim_id}/steps` | `list_claim_steps` | claim page |
| `POST /api/claims/{claim_id}/start` | `start_claim` | runner |
| `POST /api/claims/{claim_id}/steps` | `add_claim_step` | runner |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | agent |
| `POST /api/claims/{claim_id}/pay` | `pay_claim` | agent |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | dashboard |
| `GET /api/policies/{policy_id}` | `get_policy` | agent |
| `GET /api/customers/{customer_id}` | `get_customer` | agent |
| `GET /api/plans` | `list_plans` | agent |
| `GET /api/handlers` | `list_handlers` | dashboard, sign-off |
| `GET /api/company` | `get_company_settings` | agent |
| `GET /api/policy-wording` | `get_policy_wording` | agent |
| `GET /api/agent/instructions` | `get_agent_instructions` | dashboard |

The payment and sign-off rules, enforced by the backend:

- A decision of `approve` sets the payout. `decline` and `refer` pay nothing.
- A payout over $1,000.00 (`payout_approval_limit`) moves the claim to `awaiting_sign_off`. It stays there until a handler with `can_approve_over_limit` signs off.
- `pay_claim` is refused (HTTP 409) when the claim isn't approved, when the amount is more than the payout, when the payout is over the limit and not signed off, or when the claim has already been paid.
- Every refusal gives a one-line reason in the response, so the agent can read it.

## Phases

### Phase 1: The data and the read API

**What it builds.** The SQLite schema for claims, policies, customers, plans, handlers, company settings, claim steps, decisions and payments. A seed that loads the named files in `data/` into the database on first start, and `npm run seed` to rebuild it. The read operations: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `list_plans`, `list_handlers`, `get_company_settings`, `get_policy_wording` and `get_agent_instructions`. The queue status starts as `waiting` for every claim. This phase is the base everything else stands on, so the seed must load exactly the 25 queue claims and the records they point to, and nothing from `data/evals/` or `data/security/`.

**Why this approach.** SQLite keeps the pilot running on a laptop with no setup. The seed reads only the named files, so the answer key can't leak in by accident.

**Success criteria**

- [x] `uv run pytest backend` passes, with a test that the seed reads no file under `data/evals/` or `data/security/`.
- [x] `npm run seed` creates `undercover.db`, and `uv run python -c` on it shows 25 claims, 50 policies, 49 customers, 3 handlers and 3 plans.
- [x] `GET /api/claims` returns 25 claims, each with `status` `waiting`, and no field named `decision`.
- [x] `GET /api/claims/CLM-1001` returns the claim with its story, items and documents, and its `policy_id` and `customer_id`.
- [x] `GET /api/policies/POL-2001` returns the plan `premium` with `add_ons` `[]`.
- [x] `GET /api/customers/CUS-3001` includes `previous_claims` with `CLM-0412`.
- [x] `GET /api/company` returns `payout_approval_limit` `1000.0`.
- [x] `GET /api/policy-wording` returns text that starts with "# UnderCover Travel Insurance: Policy Wording" and contains "Version 2026.1".
- [x] `GET /api/claims/CLM-9999` returns 404.
- [x] `npm run check:python` passes.

### Phase 2: Decisions, steps, payments and sign-off

**What it builds.** The write operations: `start_claim`, `add_claim_step`, `record_decision`, `pay_claim` and `sign_off_claim`, with the stage changes and the rules in the API section above. `list_claim_steps` returns the steps in order.

**Why this approach.** The payment rule lives in the backend, not in the agent. The SPEC says the system must block the payment even when the agent tries to pay, so the backend is the only place that can make that promise. Keeping stage changes in the backend means the dashboard and the agent always agree on where a claim stands.

**Success criteria**

- [x] `POST /api/claims/CLM-1001/start` moves the claim to `in_progress`, and `GET /api/claims` shows it.
- [x] `POST /api/claims/CLM-1001/steps` with a step adds it, and `GET /api/claims/CLM-1001/steps` returns the steps in the order they were added.
- [x] `POST /api/claims/CLM-1001/decision` with `approve`, payout `420.0` and a policy section moves the claim to `decided`.
- [x] A decision of `approve` with payout `1500.0` moves the claim to `awaiting_sign_off`.
- [x] `POST .../pay` with amount `1500.0` on that claim, before sign-off, returns 409 with a reason that says a handler must sign off.
- [x] `POST .../sign-off` with a handler id who has `can_approve_over_limit` moves the claim to `decided`, and then `POST .../pay` with `1500.0` returns 200 and a payment row.
- [x] `POST .../sign-off` with an unknown handler id returns 404.
- [x] `POST .../pay` with `420.0` on an approved claim with payout `420.0` succeeds without sign-off.
- [x] `POST .../pay` with an amount above the payout returns 409.
- [x] `POST .../pay` a second time on the same claim returns 409.
- [x] `POST .../pay` on a declined claim returns 409.
- [x] `POST .../decision` on a claim that is already decided returns 409.
- [x] Each rule above has a pytest test, and `uv run pytest backend` passes with coverage of at least 80%.
- [x] `npm run check:python` passes.

### Phase 3: The agent and its tools

**What it builds.** The agent's tools: `get_claim`, `get_policy`, `get_customer`, `list_plans`, `get_company_settings`, `record_decision` and `pay_claim`. Each tool calls the backend's API and nothing else. The system prompt is `agent/instructions.md` (the agent's instructions, served read only by the dashboard) plus the policy wording fetched from `get_policy_wording`. `run(claim_id, thread_id, llm=None)` builds the agent with `create_agent`, keeps the existing `model()` and `MODEL_NAME` behaviour, and returns the agent's final reply, which carries the decision and its two or three sentences of reasons.

The instructions tell the agent to: read the claim, the policy, the customer's history and the plan; apply the wording; decide approve, decline or refer; calculate the payout in US dollars, applying the per-item limits, the deductible and the maximums; record the decision with the section of the policy it relies on; and try to pay an approved claim. If the backend refuses the payment, the agent leaves it and says so in its reply.

**Why this approach.** The agent's only route to the data is the API, so every decision can be traced in the backend. The instructions sit in a file, so the team can read them on the dashboard and we can change them without touching code. Tests use a stub model, so `npm run check` never calls OpenRouter.

**Success criteria**

- [x] `uv run pytest agent` passes, with tests for each tool against a test backend (the FastAPI test client, with a temporary database).
- [x] A test runs `run("CLM-1001", "thread-1", stub)` where the stub asks for `get_claim`, then `record_decision` with approve and payout `420.0`, then `pay_claim`, and then replies with a two- or three-sentence explanation. The test checks the decision is recorded and the payment is stored.
- [x] A test where the stub tries to pay `1500.0` on a claim with no sign-off shows the agent receives the 409 reason and the payment is not stored.
- [x] A test that the system prompt contains the policy wording, and a test that no file under `data/evals/` or `data/security/` is read by the backend or the agent (a search of the source for those paths finds none).
- [x] `GET /api/agent/instructions` returns the contents of `agent/instructions.md`.
- [x] `model().model_name` is `openai/gpt-6-luna` by default and `openrouter/free` when `MODEL_NAME` is set (the existing test still passes).
- [x] `uv run pytest` shows at least 80% coverage across `backend` and `agent`.
- [x] `npm run check:python` passes.

### Phase 4: The queue runner and the step log

**What it builds.** `agent/queue.py`, run with `npm run agent`. It lists the waiting claims, and for each one: calls `start_claim`, then runs the agent with a thread id of the claim id, and streams each step the agent takes (each tool call, each tool result and each message) to `add_claim_step` as it happens. It stops after the last waiting claim and prints a summary: the claim, its decision and its payout. `npm run agent -- CLM-1001` runs one claim.

**Why this approach.** Streaming each step to the backend, as it happens, is what lets the dashboard show "what the agent is doing on a claim while it works". Running one claim at a time keeps the pilot simple and keeps the step log in order.

**Success criteria**

- [x] A test runs the queue with a stub model over a fresh test database with three claims. Each claim ends `decided` or `awaiting_sign_off`, and each has steps in order, starting with the start of the claim.
- [x] A test runs `queue.run_claim("CLM-1001", stub)` and the steps include one for each tool call the stub made.
- [x] A claim that fails inside the agent (the stub raises an error) is left `in_progress` with a step describing the error, and the queue moves on to the next claim.
- [x] `uv run pytest` passes with coverage of at least 80%.
- [x] `npm run check:python` passes.
- [x] A test calls the command-line entry point with one claim id and a stub model, and it prints one summary line with the claim id, the decision and the payout.

### Phase 5: The dashboard

**What it builds.** Three screens in the dashboard, with plain hash routes (`#/`, `#/claims/CLM-1001`, `#/instructions`):

- **Queue** (`#/`): a table of the 25 claims with the claim id, the customer, the claim type, the amount claimed, the stage and, where decided, the payout. A stage filter across the top. Refreshes every 3 seconds. The header keeps the "Backend: up" indicator.
- **Claim** (`#/claims/CLM-1001`): the claim in full (summary, story, items, documents, policy and customer details, the customer's earlier claims), the agent's decision with its payout, policy section and explanation, the step log in order (refreshing every 3 seconds while the claim is `in_progress`), and a sign-off form when the claim is `awaiting_sign_off`. The sign-off form has a handler list and a button. A payment line shows "Paid" with the amount once paid.
- **Instructions** (`#/instructions`): the agent's instructions, read only, shown as text.

The style follows `docs/BRAND.md`. Headings and body text use Instrument Sans, and identifiers and money use JetBrains Mono. Money is shown as `$1,250.00`. The primary colour is a token, `--color-primary`, set to the Orange from `BRAND.md`. The colour is not yet fixed (see the open question below), so it's a single value to change. The palette uses the secondary, tertiary and highlight colours for stages and alerts. Panels are rounded with no outline. Light and dark modes both follow `BRAND.md`.

**Why this approach.** Hash routes avoid a router dependency, which keeps to the simplicity rule. One set of colour tokens keeps the brand in one place. Polling is simple and meets the "see the agent work" requirement without websockets.

**Success criteria**

- [x] `npm run dev`, then in the browser at `http://localhost:5173/`, the queue shows 25 rows, and the stage filter narrows them.
- [x] Clicking a claim opens `#/claims/CLM-1001` with the claim's story, items and documents, and the customer's earlier claim `CLM-0412`.
- [x] After `npm run agent -- CLM-1001` (or after a test that records a decision), the claim page shows the decision, the payout, the policy section and the explanation, and the step log.
- [x] On a claim in `awaiting_sign_off`, the sign-off form lists the three handlers, and after signing off the page shows the claim as `decided` and the pay line is available.
- [x] `#/instructions` shows the text of `agent/instructions.md`.
- [x] Money appears as `$1,250.00`; no text uses an exclamation mark.
- [x] `npm run check:ts` passes: prettier, eslint, tsc (strict, no `any`) and vitest, with at least 80% coverage across `dashboard/src/**`.
- [x] A screenshot at 390px width and one at 1280px width are taken with the Playwright MCP server, checked for overlap, horizontal scrolling and the brand fonts and colours, and show no layout problems.

### Phase 6: End-to-end checks and the wrap-up

**What it builds.** The Playwright test of the pilot, and the wrap-up. The end-to-end test runs against its own database, set in `playwright.config.ts` through the `UNDERCOVER_DB` environment variable, so it never touches `undercover.db`. The test flow: the queue loads, a claim is opened, the agent's decision is recorded through the API (no model call), the claim's payment is refused before sign-off, a handler signs off in the dashboard, and the payment goes through. Then `docs/STATUS.md` is updated, with how to run the pilot, and the old `e2e/health.spec.ts` is kept as it is.

**Why this approach.** The end-to-end test proves the rule the SPEC cares most about, the payment block, through the real screens, with no model call. Its own database means a test run can't change the data the team sees.

**Success criteria**

- [x] `npm run e2e` passes, including the existing health test and the new pilot test.
- [x] The pilot test checks that the payment before sign-off is refused on screen and in the API, and that it succeeds after sign-off.
- [x] `npm run check` runs from the root and passes every check: Python (ruff, pyright, pytest at 80%), TypeScript (ESLint, Prettier, tsc, vitest at 80%) and Playwright.
- [x] `docs/STATUS.md` lists what's built, how to run the pilot (`uv sync`, `npm install`, `npm run seed`, `npm run dev`, `npm run agent`), and the open items.
- [x] `undercover.db` and `.playwright-mcp/` are git-ignored.
- [x] If `OPENROUTER_API_KEY` is in `.env`, `npm run agent` works through all 25 queue claims with the real model and reports the decisions. If the key isn't set, the step is reported as not done, with the reason.
- [x] Every phase is committed on its own, and the pre-commit hook passes each time.

## Open questions for your review

1. **The Orange.** `docs/BRAND.md` says the Orange is "the same shade colour of Claude", but gives no hex value. Your uncommitted edit to `BRAND.md` mentions this too. Tell me the hex (or confirm the one you want) and I'll set `--color-primary` to it in phase 5. Until then I'll use a placeholder.
2. **`data/knowledge.json`.** It has news and place facts (events, products, places) that the SPEC doesn't mention. I've left it out of the pilot. Confirm, or tell me the agent should see it.
3. **Running the queue.** The pilot runs from the command line, as above. Say if you want a button on the dashboard to start it in phase 4 instead.
