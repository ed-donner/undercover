# Pilot status

The claims pilot, explicit CLI retry, local reset command and [dashboard-trigger addendum](PLAN_DASHBOARD_TRIGGER.md) are implemented. The FastAPI/SQLite backend owns workflow records; the LangChain UnderCover Agent uses its APIs; the React dashboard shows live progress and decisions. A handler can now start a waiting claim with **Process claim**. CLI processing remains available. All verification uses scripted models and temporary databases.

## Install and configure

From the repository root, with Python 3.12, uv and Node 26 installed:

```text
uv sync
npm install
```

Installation was verified on December 24, 2026. Root `npm install` installs the git pre-commit hook and Playwright Chromium. It reported three moderate dependency advisories; no dependency upgrades were made for this pilot. Keep `.env` local and untracked. Add the agent configuration there:

```dotenv
OPENROUTER_API_KEY=your-openrouter-key
# Optional; default is openai/gpt-6-luna with low reasoning effort.
# MODEL_NAME=openrouter/free
# Optional; default shown below.
# BACKEND_URL=http://127.0.0.1:8000
```

The backend and dashboard start without model credentials. Both backend-triggered processing and CLI runs use `OPENROUTER_API_KEY` and `MODEL_NAME` and may incur API charges. Both load the root `.env` without replacing existing environment variables. Missing or empty credentials cause the dashboard processing endpoint to return 503 before reserving a waiting claim. Invalid credentials or an unavailable model can fail later during execution; inspect activity.

`BACKEND_URL` must address the running backend because background agents use HTTP even when hosted by that backend. Its default is `http://127.0.0.1:8000`; change it when using a different port. The backend also reads `DATABASE_PATH`, defaulting to `undercover.sqlite3` in the working directory. Vite optionally reads `BACKEND_PROXY` from its process environment, defaulting to `http://127.0.0.1:8000`.

## Run the pilot

```text
npm run dev
```

- Dashboard: http://localhost:5173
- Backend health: http://127.0.0.1:8000/api/health, returning `{"status":"ok"}`
- API reference: http://127.0.0.1:8000/docs

Startup creates the SQLite database and seeds 25 waiting claims in source order. Reopening or restarting preserves decisions, sign-offs, simulated payments and activity. The loader reads an explicit allowlist of business files. Evaluation records, held-out claims, the claims manual and security fixtures are not imported or served. Only the payout approval limit and currency are retained from company settings; manual-only rules are not agent instructions.

In the dashboard, choose **Process claim** beside a waiting claim. It sends a bodyless `POST /api/claims/{claim_id}/process`. The backend validates model configuration, atomically reserves the claim with a unique thread ID, records its start and returns HTTP 202 with `claim_id`, `thread_id` and `state: "in_progress"`. The existing agent then runs in a background worker thread; API requests and dashboard polling remain responsive. Selecting the queue entry opens its evidence, activity and eventual decision.

The button disables while submitting and disappears once the claim is reserved. A failed request shows feedback against that claim and refreshes saved state before allowing another attempt. If that read also fails, **Check status** performs a read only; it does not submit another processing request. Reloading the dashboard shows persisted state. Unknown claims return 404 and non-waiting claims return 409.

Alternatively, leave the backend running and use another terminal at the repository root to process one waiting claim:

```text
uv run -m agent CLM-1001
```

Or process every waiting claim sequentially in queue order:

```text
uv run -m agent
```

Dashboard and CLI processing share atomic reservation, execution and API tools. The background runner calls `agent.main.run_reserved` without reserving twice; both paths use `execute` to fetch instructions/evidence and post activity, decisions and payments. Each claim receives its own generated thread ID. Concurrent dashboard clicks, multiple handlers and CLI/dashboard races have one winner and cannot replace an existing run, decision or payment. Queue mode skips claims already started or reserved concurrently. The commands print persisted outcomes, continue after individual failures and exit nonzero if any run fails. A single ID that is missing or not waiting exits nonzero without changing the claim. There is no automatic processing on claim creation, scheduler or bulk dashboard action.

Select a queue entry in the dashboard to inspect all claim evidence, policy/trip/add-ons, customer claim history, plans, decision calculation, explanation and relevant wording. Queue, detail and activity views poll every 1.5 seconds while mounted. Read-only agent instructions are available from the header. Tool activity records API actions and concise result summaries, not private model reasoning.

## Retry failed processing

Restart the backend after updating the code so its automatic SQLite migration adds the persisted `run_failed` flag and backfills failures for each claim's current thread. Existing evidence, decisions, payments and activity are preserved; no database reset is needed.

When a claim remains **In progress**, inspect **Agent activity** and address the reported cause where possible. If the current attempt has a recorded `run_failure` and there is no decision, sign-off or payment, explicitly retry that one claim:

```text
uv run -m agent CLM-1001 --retry
```

The CLI checks eligibility, loads instructions and validates local model configuration before reserving another attempt. The backend atomically replaces the failed thread with a fresh thread and records `retry_requested` and `run_started` events. The agent then starts evidence collection again through the APIs. All earlier activity stays visible with its original thread ID; the existing dashboard polling shows the replacement attempt and outcome without a refresh. This is a new model run and may incur API charges.

A second failed attempt requires another explicit retry. The claim remains `in_progress` during retries; it is never returned to the waiting queue. `uv run -m agent` still processes waiting claims only, and the ordinary single-claim command still requires a waiting claim. `--retry` without a claim ID is a usage error. There is no bulk retry, automatic retry, model-context resume or dashboard retry button.

A live in-progress claim, a claim with only an older thread's failure, or a claim without recorded failure is ineligible. A recorded decision is also ineligible, even if a later tool call failed: use the existing sign-off or **Retry payment** flow instead. Processing retry never clears a decision, sign-off or payment. Late writes from a failed or retired attempt are rejected. Payment requests now require both `amount` and `decision_thread_id`; the built-in agent and dashboard supply the approved decision's thread, and the backend rejects mismatches.

Concurrent retry requests observing the same failed thread have one winner. A stale request receives a conflict and starts no model. If the reservation response is lost, malformed or indicates a server error, the CLI reports uncertainty, starts no model and does not resubmit. Inspect the current thread and activity before taking further action. A crash after reservation can still leave an in-progress claim without a failure event; durable recovery is outside this pilot. Do not assume an old failure proves that the new attempt failed.

## Sign-off and simulated payments

Decisions and payments are separate. Approvals up to and including $1,000 can be paid by the agent through the separate payment API. Approvals over $1,000 remain approved, unpaid and `waiting_for_sign_off`. The backend blocks payment even if a caller tries to bypass the dashboard.

For a larger approval, select an eligible handler and choose **Sign off and pay**. Sign-off stores the handler, timestamp, decision and approved amount, then the dashboard requests payment separately. If payment fails, sign-off remains recorded; **Retry payment** sends only the payment request. An approved smaller claim left unpaid also offers payment retry. Check the latest payment status after an uncertain network response; duplicate payments are rejected transactionally.

Declines and referrals are decided without payment controls. The pilot displays referrals for human consideration but has no handler decision override or referral-resolution workflow. There is no sign-in: the selected handler is an operational record, not authenticated identity. All amounts are USD and all payments are simulated.

## Failures and local reset

Policy and customer tools are bound to the IDs in the assigned claim, fetched through the backend API before tools are exposed to the model. The model supplies no IDs to these two tools. This prevents a claim ID such as `CLM-1001` from being sent to policy/customer endpoints, including when evidence tools run in parallel. Different claims can share a customer; IDs are never derived by changing an identifier prefix.

HTTP failures now include the method, endpoint path and status in the CLI and the recorded failure activity, for example `GET /api/policies/POL-2001 returned HTTP 404`. Credentials, query strings, response bodies and model content are not included. Earlier stored failures retain their original summaries. Retrying starts a fresh process with the current tool definitions; no claim reset is needed for this fix.

A run that fails before its decision remains `in_progress` for investigation. Inspect **Agent activity**, the CLI error and the persisted state. Completed decisions and payments survive later errors. Failure activity is recorded when the backend is reachable; backend outages or abrupt process termination can prevent that final event. There is no automatic retry or resume for in-progress claims. The explicit `--retry` command is available only for a current recorded failure with no decision; it starts a fresh attempt. Do not silently reset or pay a failed claim.

Dashboard background execution uses FastAPI's in-process tasks and is not durable. Stopping the backend or triggering a development reload can interrupt active processing, potentially without a final failure event. Reservation and prior writes remain stored; restart does not resume a task. Scheduling failures and caught execution failures record safe failure activity when persistence is available. The dashboard offers no processing button for an in-progress failure; investigate it and use the explicit CLI retry only when eligible. A claim interrupted without recorded failure requires investigation; do not infer failure from elapsed time or blindly rerun/reset it.

For a deliberate local reset, stop all agent commands and `npm run dev` first. Preview what will be cleared:

```text
uv run -m backend.reset_claims --dry-run
```

Then reset every claim to `waiting`:

```text
uv run -m backend.reset_claims
```

The command creates a full SQLite backup beside the database and prints its path. It atomically clears each claim's current thread, failure flag, decision, payout, sign-off and simulated payment, and removes agent activity. Clearing these results together lets the agent process the queue from the beginning. All claim evidence, queue order, policies, customers and their prior claim history, plans, handlers, wording and instructions are preserved. It does not reload changed seed files. There is no reset API.

The default database is `undercover.sqlite3` in the working directory, or the path in the process environment variable `DATABASE_PATH`. Override it explicitly when needed:

```text
uv run -m backend.reset_claims --database path/to/claims.sqlite3
```

The command requires an existing initialized pilot database and exits nonzero without creating a database when the path is missing or invalid. Dry-run mode changes nothing and creates no backup. Keep the printed backup if earlier results or activity matter. To restore it, stop services and replace the working database with that backup using your file manager. Tests exercise only temporary databases and do not reset the working queue.

## Verification

Stop `npm run dev` before running the complete check; Vite prevents two development servers for the same project. Then run:

```text
npm run check
```

Individual checks are `npm run check:python`, `npm run check:ts` and `npm run e2e`. Do not bypass the pre-commit hook. Python and TypeScript retain their original 80% coverage thresholds and lint/type rules.

- Python: 104 tests; 99.37% coverage. Coverage includes persistence, API contracts, exact money, payment/sign-off boundaries, API-only tools, CLI/retry races, stale writes, safe errors and backed-up resets. New processing tests prove 202 is sent before a slow model finishes, concurrent API reads remain responsive, configuration errors leave claims waiting, duplicate starts have one owner, and scheduling/execution failures preserve stored results.
- TypeScript: 21 component tests; 98% statement coverage. Tests cover queue/details, instructions, polling cleanup, sign-off/payment retry, processing pending/accepted/conflict/service errors, uncertain-response reconciliation and protection against older poll responses overwriting an accepted state.
- Playwright: 17 passing journeys in [e2e/claims.spec.ts](../e2e/claims.spec.ts), using isolated servers on ports 8001 and 5174, fresh temporary SQLite databases, and scripted LangChain models. Eight dashboard-processing journeys cover paid approval at $1,000, unpaid approval at $1,000.01 until sign-off, decline, referral, failure, missing configuration, concurrent starts, mobile keyboard operation and persisted state after reload. The nine existing CLI/retry/payment journeys remain green. [backend/tests/dashboard_app.py](../backend/tests/dashboard_app.py) injects browser-test models; production has no stub-mode switch.
- Playwright MCP inspection on December 25, 2026: desktop at 1440px and mobile at 390px, keyboard processing, disabled pending feedback, live outcomes, sign-off/payment, failure activity and uncertain-request status checks. No horizontal overflow or unexpected console errors. Deliberately aborted requests and an injected 503 produced expected console errors; normal flows and fresh navigation had none. Earlier CLI-retry and payment-retry browser checks remain covered by automated journeys.

The complete `npm run check` passed on December 25 in a separate workspace because the user's development server was running. No Vite lock was bypassed, thresholds changed or working claims processed. Implementation phases were committed with the hook enabled; nothing was pushed.

All automated tests use stubs and make no real model calls. Synthetic arithmetic fixtures check the transmission and storage of representative policy calculations, including caps, add-ons, reimbursements and a once-only deductible. These checks do not establish live model decision accuracy. No evaluation answer keys were read, and no cloud resources, real payments or customer messages were created.
