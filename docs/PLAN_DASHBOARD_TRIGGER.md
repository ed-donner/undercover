# Pilot plan addendum: Process claim from the dashboard

## Purpose and status

Extend [the pilot plan](PLAN.md) so a handler can start the UnderCover Agent from a **Process claim** button on each waiting claim in the dashboard. The backend accepts the request, starts the agent in the background, and persists the agent's activity and decision through its existing APIs. The handler follows progress without leaving the dashboard or running a terminal command.

Implementation was requested and completed on December 25, 2026. All five phases are verified. Existing CLI retry, reset and payment protections remain supported. See [current status](STATUS.md) for configuration and operation.

## Relationship to the pilot plan

This addendum supersedes only the original plan's exclusion of a dashboard run button and its CLI-only triggering approach. All existing requirements for evidence, decisions, activity, payment controls, tests and API-only agent access still apply. Keep both CLI commands as alternative entry points into the same processing workflow.

Build the pilot's persistence, workflow APIs and agent before implementing the backend phases below. Build the pilot's queue and detail screens before adding the button. Complete this addendum before the final pilot handover if both plans are authorized for implementation together.

## Agreed workflow

1. A handler clicks **Process claim** beside a waiting claim.
2. The dashboard calls `POST /api/claims/{claim_id}/process`, with the claim ID in the path and no request body.
3. The backend atomically reserves the waiting claim, assigns a unique thread ID, changes its state to `in_progress`, and records the run-start activity. It schedules background execution and returns HTTP 202 without waiting for the model's decision.
4. The background runner invokes `run_reserved(claim_id, thread_id)`, which shares the existing execution body with `run(claim_id, thread_id)` and CLI retries, without reserving twice. The agent fetches its instructions and reads the claim, policy, customer history and policy wording through backend GET endpoints.
5. The agent records operational activity and submits its outcome, payout calculation, explanation and policy references through the existing POST endpoints. Agent tools continue to use HTTP; they do not read SQLite or local business files directly.
6. For an approval up to $1,000, the agent can request the separate simulated payment operation. An approval over $1,000 stays unpaid and `waiting_for_sign_off` until a handler uses the existing sign-off flow. Declines and referrals become `decided` without payment.
7. Dashboard polling refreshes the queue, claim details and activity, showing the persisted progress and decision without a manual page refresh.

## API and execution decisions

- Give the process endpoint operation ID `process_claim`, a one-line docstring, and a typed response with required `claim_id`, `thread_id` and `state` fields. The accepted state is `in_progress`.
- Return 404 for an unknown claim and 409 for a claim that is already reserved, in progress or completed. A rejected request creates no additional run or activity. Validate required model configuration before reserving a claim; a configuration failure returns a clear service error and leaves the claim waiting without exposing secrets.
- Use one shared atomic reservation operation for dashboard and CLI starts. Concurrent clicks, multiple handlers and a CLI/dashboard race must produce one winning thread. Queue-mode CLI processing skips a claim reserved by another caller and continues.
- Separate reservation from execution internally. The existing start endpoint remains the CLI reservation path; the process endpoint uses the same service before scheduling execution. Execution with an already reserved thread must not start the claim again. Decision, activity and agent payment writes must belong to the owning thread; update their required request fields where needed. Handler payment after sign-off remains a separate handler action.
- Use FastAPI's in-process background execution for this local pilot. Run blocking agent work outside the API event loop so its HTTP tool calls can reach the same backend while it works. Keep the backend URL configurable and use the same runner and tools as the CLI.
- Scheduling or execution errors produce visible failure activity when persistence is available. If no decision exists, retain `in_progress` for investigation. Preserve any already recorded decision, sign-off or payment; never fabricate a result or automatically retry a run.
- An in-process task is not durable. Backend termination or development reload can interrupt it, and abrupt termination may prevent a final failure event. Retain the persisted state and activity for investigation and document this limitation. Do not add a queue service, restart recovery, automatic retries or new queue states in this addendum.
- No automatic processing on claim creation, scheduled processing, bulk dashboard action, cancellation, decision override or agent sign-off tool is included. Clicking **Process claim** may make real model calls using the configured credentials; automated verification uses stubs only.

## Phase 1 — Share reservation and execution between entry points

Refactor the planned CLI workflow into a shared reservation service and agent execution path. This prevents dashboard and CLI requests from processing the same claim twice while preserving the original CLI behavior.

Success criteria:

- [x] Tests show a waiting claim can be reserved once with a unique thread ID and exactly one run-start activity event.
- [x] Concurrent reservation tests, including a CLI/dashboard race, produce one owner; losing requests cannot replace the thread, decision or payment.
- [x] Agent execution accepts the reserved claim/thread pair without issuing a duplicate start. Writes with a different thread are rejected without changing stored results.
- [x] Stub-driven CLI tests retain single-claim execution and waiting-queue order, distinct thread IDs, failure reporting and continuation. Queue mode safely skips a claim reserved concurrently.
- [x] `npm run check:python` passes with the existing coverage threshold intact.

## Phase 2 — Add the backend processing endpoint

Add the asynchronous HTTP contract and background runner. Keep model work out of the request/response path so polling and agent tool requests remain responsive.

Success criteria:

- [x] With a controlled slow stub, `POST /api/claims/CLM-1001/process` returns 202 and the required claim ID, thread ID and `in_progress` state before the stub finishes.
- [x] Unknown claims return 404; duplicate requests and requests for non-waiting claims return 409. Invalid model configuration leaves the claim waiting and starts no task.
- [x] OpenAPI checks confirm `process_claim` has a unique operation ID, a one-line route docstring, a required path parameter, no request body and a typed response.
- [x] Integration tests show the background agent can call the running backend's read, activity and decision APIs while health, queue and detail requests remain responsive.
- [x] A stub failure records visible failure activity with the owning thread and no invented decision or payment. Scheduling failure is also visible; completed writes survive a later failure.
- [x] Tests use isolated databases and injected stubs without model credentials or network model calls. `npm run check:python` passes.

## Phase 3 — Add the handler's Process claim action

Add an accessible button to each waiting queue row using the existing brand and responsive layouts. Use existing polling to display the backend's persisted progress.

Success criteria:

- [x] Component tests show **Process claim** is available only for waiting claims. Its accessible name identifies the claim, and the control works with a keyboard without accidentally opening or changing another claim.
- [x] Submitting disables that claim's button immediately and sends one POST request. Acceptance updates the row to `in_progress`; polling shows subsequent activity and decision changes.
- [x] Request failures display a clear message associated with the claim. On a conflict or uncertain network result, refresh persisted state before allowing another attempt; never assume a failed response means processing did not start.
- [x] A page reload or a second browser view shows the persisted run state. The processing action is unavailable for claims already in progress, waiting for sign-off or decided.
- [x] Component tests cover pending, accepted, conflict and service-error states, and polling cleanup. `npm run check:ts` passes with existing thresholds intact.

## Phase 4 — Verify the complete dashboard journey

Exercise the button through the real backend with a controllable stub agent, then confirm the existing payment and sign-off controls still apply.

Success criteria:

- [x] Playwright tests click **Process claim** on a waiting claim and observe in-progress activity followed by a persisted decision without refreshing or invoking the CLI.
- [x] End-to-end tests cover a paid approval of $1,000, a decline, and a referral. A $1,000.01 approval remains unpaid until eligible handler sign-off and the separate payment operation.
- [x] Duplicate requests from two clients start only one agent run. A failing stub shows failure activity and no fabricated result; the dashboard offers no automatic rerun of an in-progress claim.
- [x] With the Playwright MCP server, inspect desktop and mobile layouts, keyboard operation, pending/error feedback, live updates and final decision/payment states; confirm no horizontal overflow or unexpected browser console errors.
- [x] `npm run check` passes Python, TypeScript and Playwright checks without weakening rules or thresholds. End-to-end runs use isolated databases and spend no API credits.

Verified December 25, 2026: 104 Python tests (99.37% coverage), 21 component tests (98% statement coverage), and 17 Playwright journeys pass. The full check ran in a separate workspace to respect the running development server's Vite lock. Playwright MCP inspection at 1440px and 390px confirmed pending feedback, keyboard processing, live decisions, sign-off/payment, failure activity and uncertain-request status checks. Deliberately aborted requests and the injected 503 produced expected console errors; normal journeys and a fresh navigation had none. Temporary services were stopped after review. No real model calls or working-database changes were made.

## Phase 5 — Document operation and finish verification

Update operational documentation after implementation to explain both supported triggering methods and the background runner's limits.

Success criteria:

- [x] `docs/STATUS.md` explains starting both services, required model configuration, the **Process claim** action, live progress, duplicate protection and sign-off/payment behavior.
- [x] Status retains `uv run -m agent` and `uv run -m agent CLM-1001` and explains that dashboard and CLI share reservation and execution behavior.
- [x] Status documents failure handling, interrupted tasks and the lack of durable recovery. It warns that backend restart or development reload can interrupt active processing and does not prescribe unsafe manual payment or blind reruns.
- [x] Final `npm run check` passes. Review the diff for secrets, unrelated changes, evaluation access and features outside the authorized scope.
- [x] Verified criteria are checked here, status reflects delivered behavior, and implementation phases are committed with the pre-commit hook enabled as required by `docs/PROCESS.md`. Nothing is pushed.

Final review: the full passing check above covers the final product code; subsequent changes update documentation only. Existing 80% thresholds and all lint/type rules remain intact. No evaluation files or live models were used. The pre-existing `package-lock.json` working change is outside this implementation and was left untouched and uncommitted. Each phase was committed normally with hooks enabled; no push was performed.

## Implementation gate

Implementation is authorized. Complete and verify each phase in order with stub models and isolated databases; do not run real claims during verification.
