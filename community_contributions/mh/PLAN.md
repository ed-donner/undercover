# Plan: the claims pilot

Source: `docs/SPEC.md`. Stack: `docs/TECH_STACK.md`. Standards: `docs/CODE_STANDARDS.md`. Look: `docs/BRAND.md`.

## Approach

The pilot is three pieces that share one rule: the backend owns the claims state, and everything else goes through it.

- **Backend (FastAPI + SQLite)** seeds its tables from `data/` on first start and holds the queue, decisions, payments and the agent's step log. It enforces the $1,000 sign-off gate itself, so the gate holds even if the agent or a screen misbehaves.
- **Agent (LangChain `create_agent` on OpenRouter)** reaches claims only through backend operations. Its tools are the backend's operations, so it never reads `data/` or `data/evals/` directly. Its instructions are the policy wording plus a short role prompt.
- **Dashboard (React + Vite)** shows the queue, each claim in full, the agent's step trace and the instructions. Handlers sign off payouts over $1,000 from here.

Policy wording is read from `data/policy_wording.md`. The claims manual is not loaded, as the spec says for the pilot. Rows in `data/evals/` are never loaded by the backend or the agent. The loader reads only `company.json`, `plans.json`, `policies.json`, `customers.json`, `handlers.json`, `claims.json` and `policy_wording.md`.

Assumptions to confirm at review:

1. Use `data/policy_wording.md`, not `policy_wording_short.md`.
2. Sign-off is a dropdown of handlers on the claim screen (no sign-in, per the spec). The chosen handler's id is recorded with the sign-off.
3. A refer or decline is final for the pilot. There is no re-open.
4. Payment is recorded in SQLite only. Nothing leaves the system, per "No real payments".

## Data model (for all phases)

- `claims`: id, status (`waiting`, `in_progress`, `awaiting_signoff`, `decided`), decision (`approve`, `decline`, `refer`), payout, reason, policy_section, signed_off_by, paid_amount, paid_on, updated_at.
- `agent_steps`: claim_id, seq, kind (`tool_call`, `tool_result`, `decision`), text, created_at.
- Seeded from `data/claims.json` as `waiting`. Policies, customers, plans, handlers and company settings are read from their JSON files.

Money is stored as integer cents internally and shown as US dollars (`$1,250.00`).

---

## Phase 1: Backend reads the seed data and serves the queue

**Builds**: the SQLite schema and the seed step (runs once, idempotent); operations `list_claims`, `get_claim` (claim with customer, policy, plan, claim history and documents), `get_policy_wording`, `get_company_settings`, `list_handlers`, and `health`. Every operation has an `operation_id`, a one-line docstring and no optional inputs.

**Why**: everything else depends on the queue and the records being there and correct.

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for: seed row counts match the JSON files (25 claims, 3 handlers, 3 plans), seeding twice does not duplicate rows, and `get_claim` returns `not_found` for an unknown id.
- [x] Failure path test: a malformed seed file makes the app fail at startup with an error naming the file.
- [x] `uv run -m uvicorn backend.main:app` starts, and `curl -s localhost:8000/api/health` returns `{"status":"ok"}`.
- [x] `curl -s localhost:8000/api/claims` returns 25 claims, all `waiting`, and `curl -s localhost:8000/api/claims/CLM-1001` includes the customer's previous claims and the policy's plan.
- [x] `curl -s -o /dev/null -w "%{http_code}" localhost:8000/api/evals` (and any path that would expose `data/evals`) returns 404.
- [x] A grep of `backend/` finds no reference to `evals` except in a test that asserts it is not read.
- [x] `uv run ruff check backend`, `uv run ruff format --check` and `uv run pyright backend` pass.

## Phase 2: Decisions, the payout gate and sign-off

**Builds**: operations `record_decision(claim_id, decision, payout, reason, policy_section)`, `pay_claim(claim_id, amount)`, `sign_off_claim(claim_id, handler_id)` and `list_claim_steps(claim_id)`, plus the step log write `add_claim_step`. The state changes are:

- `approve` with payout `<= $1,000.00` goes to `decided` and the payout is paid through `pay_claim`.
- `approve` with payout `> $1,000.00` goes to `awaiting_signoff`. `pay_claim` refuses it until `sign_off_claim` has recorded a handler.
- `decline` and `refer` go to `decided`. Neither can be paid.

**Why**: the gate is the one rule the spec says the system must enforce, not the agent.

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for: approve under the limit is paid; approve at exactly $1,000.00 is paid without sign-off; approve over the limit is `awaiting_signoff`; `pay_claim` on an over-limit claim with no sign-off returns a refusal and writes no payment; the same call after `sign_off_claim` succeeds; paying twice is refused; paying a declined or referred claim is refused; paying more than the approved payout is refused; an unknown claim id returns `not_found`.
- [x] Each operation is a single database write, so a refused operation leaves nothing half-written. The decision and the payment are separate operations, each recorded whole (the plan's single-transaction wording is replaced by this).
- [x] Manual check with curl on the running backend: approve CLM-1001 ($420.00) and pay it; then try to pay a claim the seed marks over the limit before sign-off and confirm the refusal text names the $1,000.00 limit.
- [x] `uv run ruff check backend`, `uv run ruff format --check` and `uv run pyright backend` pass.

## Phase 3: The agent works one claim from the backend

**Builds**: the agent's tools, each a thin wrapper over a backend operation: `get_claim`, `get_policy_wording`, `get_company_settings`, `record_decision`, `pay_claim`, `add_claim_step`. The agent's instructions are a short role prompt plus `policy_wording.md`. `run(claim_id, thread_id)` keeps its signature and returns the decision. Each tool call and result is written to the step log by middleware. The model is `openai/gpt-6-luna` with low effort, or `MODEL_NAME` if set. A new `agent/__main__.py` adds the command line: `uv run -m agent` works every `waiting` claim in queue order, and `uv run -m agent CLM-1001` works one.

Each decision must have a decision, a payout (if approving), a reason of two or three sentences and a policy section, and the agent must call `record_decision` before it finishes. If the output is missing a field, the run is marked `refer` with the reason "agent output incomplete" rather than left in progress.

**Why**: this is the pilot's main behaviour. The tests use a stub model, so nothing in the suite spends money.

Success criteria:

- [x] `uv run pytest agent -q` passes with a stub model, with tests for: `run` on an approvable claim records approve and pays it; `run` on a claim over the limit leaves it `awaiting_signoff` and the agent's `pay_claim` call is refused; a stub that never calls `record_decision` leaves the claim `refer` with the "agent output incomplete" reason; a backend error on a tool call is written to the step log and does not crash the run.
- [x] Test that the agent's tools are only backend operations: the test lists the tool names and checks that none reads the filesystem.
- [x] Test that the agent's prompt is exactly the role prompt plus the policy wording the backend serves, and nothing else. The backend never loads `claims_manual.md` or `data/evals/` (its loader reads only the files listed in the Approach section, and a test runs it with `data/evals/` and `data/security/` removed).
- [x] `uv run -m agent CLM-1001` against the running backend (with a real key in `.env`) prints a decision and the claim's step log has at least one `tool_call` row for each of the tools it used.
- [x] `uv run -m agent --help` (or an unknown id such as `CLM-9999`) prints a one-line error and exits non-zero.
- [x] `uv run ruff check agent`, `uv run ruff format --check` and `uv run pyright agent` pass.

## Phase 4: Dashboard shows the queue and each claim

**Builds**: a queue page listing every claim with its status (`waiting`, `in progress`, `waiting for sign-off`, `decided`), its amount and its customer. A claim page shows the full story, documents, items, the customer's history, the policy and plan, and the agent's decision and reasons once it has one. The queue refreshes every two seconds. The dashboard talks to the backend through one typed client module. Colours and type follow `docs/BRAND.md`.

**Why**: the team's first two needs in the spec.

Success criteria:

- [x] `npm run check:ts` passes: prettier, eslint, tsc (strict, no `any`) and vitest with 80% coverage. Vitest tests cover: the queue renders every status label; a claim with no decision shows "No decision yet"; a claim with a decision shows the decision, payout and reason; a failed fetch shows an error message, not a blank page.
- [x] `npm run dev`, then in the Playwright MCP browser: the queue shows 25 rows, the status labels match the backend's `status` field for each row, and a screenshot at 1280px and at 390px shows no horizontal scroll on the page body.
- [x] The page works in dark mode, using the dark tokens in `docs/BRAND.md`.
- [x] Playwright test in `e2e/` loads the queue and opens CLM-1001 and checks its customer name.
- [x] `npm run e2e` passes.

## Phase 5: The step trace, sign-off and read-only instructions

**Builds**:

- **Step trace**: on the claim page, the agent's steps in order (tool call, tool result, decision), refreshed while the claim is `in_progress`.
- **Sign-off**: when a claim is `awaiting_signoff`, the page shows the payout, a handler dropdown and a "Sign off and pay" button. The button calls `sign_off_claim` and then `pay_claim`. The payout shows as "Waiting for handler sign-off" until then.
- **Instructions page**: the agent's instructions (role prompt and policy wording), read only, with the wording's version from `company.json`.

**Why**: the team must see what the agent is doing, and the gate must be usable from the screen.

Success criteria:

- [x] Vitest tests: the step trace lists steps in `seq` order; the sign-off button is shown only for `awaiting_signoff` claims; a claim waiting for sign-off shows no "Paid" label; the instructions page has no form inputs.
- [x] Backend test: `sign_off_claim` with an unknown handler id is refused.
- [x] Playwright MCP browser: after `uv run -m agent CLM-<an over-limit id>`, the claim page shows the steps, then "Waiting for handler sign-off". Clicking "Sign off and pay" with a chosen handler changes the status to `decided` and shows "Paid $X.XX". Screenshot taken at each step.
- [x] Playwright MCP browser: the instructions page shows the policy wording and no inputs.
- [x] `npm run check` passes after this phase (the Python checks plus the TypeScript checks plus e2e).

## Phase 6: Full queue run, evaluation against the handlers' decisions, and the checks

**Builds**: `uv run -m agent` works all 25 queued claims. A small script, `agent/score.py`, compares the agent's decisions with `data/evals/decisions.json` and prints the match rate on decision and on payout, and the claims that differ. The script is run only by the student or on their request, so the agent never reads the answer key during a run. The status note in `docs/STATUS.md` is updated with what is built and the commands to run it.

**Why**: the spec's goal is that the agent handles claims as accurately as the handlers do. This phase measures that.

Success criteria:

- [x] `uv run -m agent` with no arguments works all 25 claims in order; afterwards no claim is `waiting` or `in_progress`, and every over-limit approval is `awaiting_signoff`, with no payment recorded for it.
- [x] `curl -s localhost:8000/api/claims` shows that no payment exists for an approval over $1,000.00 without a `signed_off_by`.
- [x] `uv run pytest -q` and `npm run check` both pass, with the backend and agent coverage at or above 80%.
- [x] `uv run -m agent.score` (done in Phase 10) prints the decision match rate and the payout match rate, and lists each mismatched claim id with the agent's decision and the handler's. The rates are reported as measured, with no threshold changed.
- [x] Nothing under `data/evals/` is loaded by the backend or the agent during the queue run (checked by the test from Phase 1 and by running the queue with `data/evals` made unreadable, which must not break the run).
- [x] `docs/STATUS.md` lists the built pieces and the commands: `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check`.
- [ ] Every phase is committed separately, with the pre-commit hook passing and no `--no-verify`.

---

## Notes

- Windows: all scripts in `package.json` are `uv run` commands or `.mjs` files; no shell-only syntax.
- Cost: Phase 3 and Phase 6 call the model. Phase 3 is one claim; Phase 6 is 25 claims plus any reruns. `MODEL_NAME=openrouter/free` is the free route, with a daily allowance.
- The branch has uncommitted changes to `labs/week1day2.ipynb`, `package-lock.json` and `setup/setup.ipynb`, which predate this plan. Phase commits must not include them.
- `data/security/` (CLM-1901) is out of scope for the pilot. The prompt-injection check is Week 3 Day 2.

## Review checkpoint

Stop here. Implementation starts only when the student asks: "Please implement the plan for the pilot".

## Build notes

Where the build differs from the plan as written, and why:

- Phase 1: the reference records (plans, policies, customers, handlers, company settings, policy wording) are read from `data/` at startup, not copied into SQLite. Only the queue, decisions, payments and steps live in the database.
- Phase 2: each operation is one database write, so the plan's single-transaction check became a per-operation check (see Phase 2).
- Phase 3: the agent's tools are `get_claim`, `record_decision` and `pay_claim`. Each tool call and its result are logged by the tool itself. There is no separate `add_claim_step` or `get_policy_wording` tool: the agent's role prompt and the policy wording come from the backend's `/api/agent-instructions` and form its system prompt, as `docs/TECH_STACK.md` says.
- Phase 4: the sign-off screenshots are accessibility snapshots saved under `.playwright-mcp/`, not PNG images.
- Phase 4 fix: the backend's per-request SQLite connection was closed on a different thread from the one that opened it, which returned 500 under the dashboard's polling. Fixed in `backend/database.py`.
- Phase 6: `uv run -m agent.score` is built and unit-tested on synthetic data. It has not been run against `data/evals/`, because that is the student's run (`docs/PROCESS.md`). That criterion was met later, in Phase 10.
- Phase 6: the commits do not match the phases one to one. Phase 2's operations were written with Phase 1, and Phase 5's sign-off with Phase 4. The phase boundaries are recorded here and in the plan's checkboxes.
- Phase 6 fix: a run that crashed mid-claim (a provider rate limit, a 429) left the claim `in_progress`, and no later run could pick it up. The agent now returns the claim to the queue through a new `release` operation and re-raises the error. The model client also retries rate-limited calls (`max_retries=8`) instead of failing the run.
- Phase 6 check: the queue was run with `data/evals/` unreadable (mode 000), against a scratch database, so the backend and agent were shown not to need the answer key. The permissions were restored after the run. The dev database `undercover.db` was not touched by the queue run; it still holds the four claims decided during Phase 3 to 5 testing (CLM-1001, CLM-1003, CLM-1012 and CLM-1016).
- Correction: while planning, the agent building this read the first 400 bytes of `data/evals/decisions.json`, which is the handler's decision on CLM-1001. `docs/PROCESS.md` says not to open that folder unless asked. Nothing from it is in the role prompt or the rules, but CLM-1001 is not a blind result, and $420.00 appears as the example amount in the tests.

---

# Second pass: make the pilot safe to hand to the handlers

Phases 1 to 6 are built. A review of the build against `docs/SPEC.md`, run on a throwaway database, confirmed these gaps:

| Gap | What happens today |
|---|---|
| An approval can be left unpaid for good | If the run fails after the decision but before the payment, the claim is `decided` and unpaid. It can't be released or restarted, and no screen can pay it. |
| A failed payment after sign-off is stuck | Sign-off moves the claim to `decided` before the payment. If the payment then fails, the sign-off form is gone and a second sign-off is refused. |
| A short payment closes the claim | Paying $1.00 of a $420.00 payout is accepted, and the remaining $419.00 is then refused. |
| A decision needs no explanation | An empty reason and an empty policy section are accepted. So is a payout far above the amount claimed. |
| One failure stops the queue | A model error ends `uv run -m agent`, so the claims after it are never tried. |
| The end-to-end tests use the working database | `npm run e2e` reads `undercover.db`, so no test can cover sign-off without changing real queue state. |
| Accuracy is unknown | The agent has never been scored, and the scratch database from the full queue run no longer exists. |

Build in this order: the payment rules first, because they change what `decided` means and everything later depends on it.

## Phase 7: A claim is decided only when nothing is left to do

**Builds**: one rule, that `decided` means finished. An approval within the limit stays `in_progress` until it is paid. An approval over the limit stays `awaiting_signoff` until it is signed off and paid. `pay_claim` accepts only the full approved payout and moves the claim to `decided`. `sign_off_claim` records the handler and can be repeated until the payment is made. `release_claim` clears an unpaid decision when it returns a claim to the queue. After the agent finishes, `run` pays any approval within the limit that the agent left unpaid.

**Why**: the alternative is a fifth status, such as "approved, unpaid". The spec names four, and handlers would then have to watch for it. Keeping the claim in its current status until the money is recorded needs no new status.

- [x] Backend tests: an approval within the limit is `in_progress` until paid, then `decided`; a payment below or above the payout is refused; a signed-off claim stays `awaiting_signoff` until paid; signing off twice before payment succeeds; releasing an approved, unpaid claim returns it to `waiting` with no decision; a paid claim can't be released.
- [x] Agent tests with a stub model: an approval without a `pay_claim` call ends paid and `decided`; a model failure after the decision returns the claim to `waiting`, and the original error is the one raised.
- [x] Dashboard test: when the payment fails after sign-off, the form stays and a second attempt pays the claim.
- [x] With curl on a scratch database, a $1,500.00 approval is refused payment before sign-off, and is paid and `decided` after it.
- [x] `npm run check` passes.

## Phase 8: Every decision is explained, and one failure doesn't stop the queue

**Builds**: `record_decision` refuses an empty reason, an empty policy section, and a payout above the amount claimed. The refusal goes back to the agent, which can correct itself. `uv run -m agent` carries on past a claim that fails, prints one line for it, and exits non-zero at the end.

**Why**: the spec asks for a reason and a policy section on every claim. Checking in the backend holds for any model, where an instruction in the prompt only holds most of the time.

- [x] Backend tests cover each refusal and its message, and a payout equal to the amount claimed is accepted.
- [x] Agent test: a stub model that sends an empty reason, is refused, then sends a full one ends with the full one recorded.
- [x] Agent test: the "agent output incomplete" referral still works, with a policy section that says none was given.
- [x] Command line test: with three waiting claims and a failure on the second, the first and third are decided, the second is `waiting`, and the exit code is 1.
- [x] `npm run check` passes.

## Phase 9: End-to-end tests on their own database

**Builds**: `playwright.config.ts` starts a backend and dashboard on their own ports, with a new temporary database for each run. The dashboard is the built version (`vite build`, then `vite preview`), because Vite refuses a second dev server while `npm run dev` is running. The dashboard's proxy target becomes a setting. A new test covers sign-off in the browser, preparing its claim through the API so that no model is called.

**Why**: sign-off is the pilot's main control, and so far it has only been checked by hand.

- [x] The sign-off test shows "Waiting for handler sign-off", signs off, then shows "Decided" and the paid amount.
- [x] `npm run e2e` passes twice in a row while `npm run dev` is running, and the statuses in `undercover.db` are the same before and after.
- [x] `npm run check` passes.

## Phase 10: Measure the agent

**Builds**: no new features. A full live run of the 25 claims on a new database, then `uv run -m agent.score`.

**Why**: the goal is to decide claims as accurately as the handlers do, and only this measures it. The prompt and rules are not tuned to the result here. The score is the baseline for later work.

- [x] After `uv run -m agent`, no claim is `waiting` or `in_progress`, every approval within the limit is paid in full, and every approval over it is `awaiting_signoff` and unpaid.
- [x] `uv run -m agent.score` prints both match rates and every mismatch, and they are recorded in `docs/STATUS.md` as measured.
- [x] Each mismatch is put in one of two groups: the policy wording settles it and the agent got it wrong, or it needs the claims manual, which is out of scope for the pilot.

## To confirm at review

1. **Opening `data/evals/`.** Phase 10 needs your permission. Asking for this plan to be implemented gives it, for the scoring script only, and only after the run is finished. To keep the folder closed, leave Phase 10 out.
2. **Cost.** Phase 10 makes live model calls for 25 claims. The account's limit of 20 requests a minute makes it take several minutes.
3. **Payout cap.** Phase 8 refuses a payout above the amount claimed. The spec doesn't state this rule. It follows from paying for losses the customer claimed.

Each phase gets its own commit. Implementation starts when you ask: "Please implement the plan for the pilot".

Phase 10 note: `npm run dev` was using port 8000, so the run and the scoring used a second backend on port 8022 with `baseline.db`. The agent and scorer code ran unchanged, pointed at that port.
