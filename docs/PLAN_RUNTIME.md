# Runtime plan

Build the four steps in `docs/RUNTIME.md` in order, one phase per step. The app remains the system of record, each claim keeps its own durable graph thread, and `agentcore/` plus `runtime/` remain platform-team files. Adapt the brief's example file locations to this checkout: the backend operations currently live mainly in `backend/main.py`, and the agent service is `agent/service.py`. Commit at the end of each phase when implementing. Do not create or change AWS resources.

## Phase 1: Pause approvals and resume claims

Add a durable LangGraph pause for operational claims whose approved payment is waiting for sign-off, including payments refused by the Gateway. Keep evaluation copies non-interactive. A handler's sign-off remains the app's payment operation; after it commits, ask the agent to resume the existing claim thread. The resumed graph reads the recorded outcome from the app, ends after sign-off, and saves the decision to memory when configured. Keep resume work independent of dispatch/evaluation work.

- [x] `uv run pytest -q` passes with stubbed graph/backend/memory tests proving an over-limit approval and Gateway-refused payment pause with a saved interrupt, while an evaluation copy finishes without pausing.
- [x] Tests prove a signed-off claim resumes its saved thread, ends without another payment, saves to stand-in memory when enabled, and refuses `resume_claim` for a claim with no pending interrupt.
- [x] Backend tests prove sign-off commits payment before requesting resume, returns the updated claim even if resume fails or times out, and records a warning for that failure without undoing the sign-off.
- [x] A search of the changed claim graph and payment paths confirms the agent still has no payment authority and resumed claims do not enter or wait for dispatch/evaluation runs.

## Phase 2: Send a reviewed claim back

Let an authorized senior handler send a waiting-for-sign-off claim back with a required note of at most 1,000 characters. Preserve the sent-back decision, handler, time and note; clear the active decision and move the claim to `sent back`. Show the action and review history in the queue and claim detail. The agent resumes the same thread with the handler's note, forgets the prior decision and gets a fresh model-call allowance. A dispatch can recover a send-back the service never received. Claim reservation must ensure a resume and dispatch cannot take the same claim twice.

- [x] Backend and agent tests cover invalid/unauthorized notes, non-sign-off claims, evaluation copies, repeated or simultaneous send-back/sign-off attempts, decision history, and atomic first-taker behavior between resume and dispatch.
- [x] Stub-model graph tests verify the prior decision is cleared before the model sees the senior handler's note and identity; the model is directed to follow policy and the claims manual and refer the claim when the requested change is unsupported.
- [x] Tests cover new decisions after send-back: a within-limit approval is paid, an over-limit approval waits for sign-off again, and a refused or unreachable agent leaves the claim visibly sent back for the next dispatch.
- [x] Dashboard tests show the `sent back` queue state and the prior decision, note, sender and time beside the current decision, with the note also in claim activity.
- [x] End-to-end tests cover a senior handler sending a claim back, seeing both decisions and the note, and completing the follow-up decision through the browser.

## Phase 3: Run the agent as an AgentCore app

Replace the FastAPI service interface with `agent/entrypoint.py`, a `BedrockAgentCoreApp` entrypoint invoked by the existing `runtime/main.py`. It accepts validated operation payloads, registers background work as AgentCore async tasks, and exposes health and busy status through AgentCore. Initialize credentials and the checkpoint pool on the first request only; on Runtime, fetch credentials from Identity, reseed Python's random generator, and avoid prepared statements. Locally, require a bearer API key except for health. Route the app's agent calls either to local `/invocations` or to Runtime with `boto3.invoke_agent_runtime`, a fresh session ID, one attempt, and the specified timeouts. Add the runtime dependency group and isolated import check; keep the platform deployment files unchanged.

- [x] Starlette `TestClient` tests with work and Identity stand-ins prove import is side-effect free; Runtime credentials are fetched once on first request; initialization retries after failure; all operations accept/refuse correctly; malformed inputs and unknown operations return 400; and `/ping` reports busy until work succeeds or fails.
- [x] Auth tests prove local calls without a key get 401, local health works without a key, and Runtime calls use Identity-provided credentials without requiring the local bearer key.
- [x] Agent-client tests cover payloads and session IDs on both routes, accepted/refused replies, connection failures, Runtime error replies, and post-send timeouts or truncated replies without falsely undoing possibly-started work. Existing handler-facing conflict and timeout responses remain accurate.
- [x] `npm run check:python` and `npm run check:server` pass; the isolated runtime dependency-group import check is included in `npm run check`, and `uv.lock` contains the pinned Runtime dependency set.
- [x] With `npm run dev` stopped, `uv run --env-file .env --isolated --only-group runtime python -m runtime.main` starts the local AgentCore app on port 8080; posting `{"operation": "health"}` to `/invocations` returns `{"healthy": true}`.

## Phase 4: Make the app coordinate durable work

Move creation and review recording for dispatches, evaluations and improvement rounds into app operations that commit before invoking the agent. Replace service-side start operations with `work_run`, `work_round` and `carry_round_on`; pass run/round/proposal IDs and have the agent read reviewed proposal data from the app. The app enforces one active dispatch, evaluation or working improvement round across processes using a short database transaction and a conditional coordination-row update. Resume claims remain independent. Add minute heartbeats for runs, rounds and resumed claims, stop work only by its own ID on failure, recover records after five minutes without a heartbeat, and show stop reasons in the dashboard. Update the test stand-in and product docs, then run live local acceptance last after a single reseed.

- [x] Backend tests cover each conflicting work pair, including two simultaneous starts; only one succeeds, while a resume claim can run beside a dispatch. They also prove a start recovers work whose last heartbeat is over five minutes old and preserves the reason `The agent stopped answering`.
- [x] Tests cover work the agent did not take (the app stops its newly created run/round or clears the review), a post-send timeout (work remains active), heartbeat freshness, a failed run stopping only itself, and stopping a round together with its running evaluation without independently stopping an evaluation.
- [x] Agent tests prove it refuses work for a run that is not running or a round that is not open, records failures against only the named run/round, reads proposal review from the app, and sends heartbeats while run/round/resume work continues.
- [x] Updated end-to-end stand-in answers `/invocations` and `/ping`, receives the app address and test key, and completes or stops the work assigned to it; all existing claims and improvement Playwright journeys pass with the app creating runs, rounds and reviews.
- [x] The dashboard displays run and round stop reasons, and tests verify the revised work-start and recovery flows.
- [x] Update `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/CODE_STANDARDS.md` and `docs/STATUS.md` to describe send-back, AgentCore local/Runtime routes, app-owned coordination, Runtime dependency checks and current Windows commands.
- [x] `npm run check` passes with `.env` absent, including the Python, TypeScript, Playwright, server, context and Runtime isolated checks.
- [x] After one `npm run seed`, local live acceptance on the default model, direct route and memory off completes an N=25 dispatch, a five-claim tiny evaluation, a sent-back over-limit claim that is decided again, and a separate signed-off over-limit claim. The relevant claim pages were checked with local Playwright because no Playwright MCP connector was available; no AWS calls or changes were made.
- Live results: the N=25 dispatch worked 26 claims (14 approve, 4 decline, 5 refer, 3 waiting for sign-off); CLM-1008 was sent back and re-approved at $2,240, and Dana signed off CLM-1003 for $3,750. The held-out tiny evaluation completed 5 claims with 4/5 accuracy and 5/5 decision accuracy.
- Recorded costs: stopped dispatch attempt $0.0399; completed dispatch $0.0272; held-out tiny evaluation $0.0146. The first stopped attempt had no final cost recorded, and the send-back resume was not attributed to a run ID.
- [x] Re-run the local Runtime health check from Phase 3 and confirm product docs and status reflect the completed build and any known gaps.

## Course notebook sidenote

Read `labs/week3day4_lab2.ipynb` as context; where it differs from `docs/RUNTIME.md`, follow this brief. The notebook deploys the agent on AgentCore Runtime and points the app at it, without running the agent there as part of this build. Lab 1's `agentcore dev` also serves on port 8080, so stop it before `npm run dev`. The pause in step 1 was in the course's self-improvement build before the security build removed it; the reference is `git show week2day5-end:agent/harness.py` for `wait_for_sign_off` and `git show week2day5-end:agent/service.py` for `resume_claim`. Use those references only if implementation gets stuck, and tell the student if you do.
