# Swarm and evaluation plan

Build the swarm change in six phases. The dispatcher is a no-model LangGraph graph in `agent/dispatcher.py`, following the fan-out pattern in `labs/week2day4.ipynb`: list work, send one worker per claim, and cap concurrency. The claim agent remains an isolated durable graph per claim, so approvals can pause and resume independently. Build the model accounting first, then dispatch from the dashboard, then isolated evaluations and the scoreboard.

Sidenote from the brief: read `labs/week2day4.ipynb` and build the dispatcher in the same style as the lab. Where the lab and this brief differ, follow the brief. In particular, the product uses per-claim threads and run tags, retains claim checkpoint durability and sign-off, and uses separate persisted records for each evaluation copy; it does not use one shared claim thread or expose handler labels to the claim agent.

## Phase 1: Model, cost and active work time

Set `openai/gpt-6-luna` with low reasoning effort as the default and retain `MODEL_NAME` overrides with reasoning effort unset. Capture each OpenRouter reply's reported cost and token usage, and accumulate claim work time without including time paused for handler sign-off. Persist each call's accounting with the active dispatch or evaluation, or with no run for a standalone claim; include failed attempts in run totals. Add a backend operation for recording the model usage and elapsed-work data, and tag each claim trace with its run ID while preserving the claim/thread Langfuse session.

- [ ] Stub-model tests verify the default model and low reasoning effort, an override model with no reasoning effort, and model/effort metadata on persisted runs.
- [ ] Backend and agent tests verify OpenRouter-reported cost and tokens are recorded per call and attributed to the correct run or to no run for standalone work; failed attempts remain included in their run totals.
- [ ] Tests verify claim work duration excludes time between the sign-off interrupt and resume, and concurrent model calls do not lose or mix their usage records.
- [ ] Trace tests verify each claim retains its own session and each trace receives the correct dispatch or evaluation ID tag.
- [ ] Every new backend operation has an `operation_id`, a one-line docstring and no optional inputs; `uv run pytest -q` passes without `.env` or external calls.

## Phase 2: No-model dispatcher, recovery and run records

Add `agent/dispatcher.py` as the fifth agent component. Following the lab's graph structure, a listing node selects in-progress claims and waiting claims ordered by submission time, then a conditional fan-out sends one claim to each worker. Set graph `max_concurrency` from N. Each worker calls one harness function that resumes an in-progress claim or starts a waiting claim, using that claim's own thread and checkpointer. Skip claims already being resumed by the agent service after sign-off. The dispatcher persists its run and item statuses in the backend but does not checkpoint dispatcher progress; a later dispatch picks up claim threads left in progress after a restart.

Apply the specified retry policy: retry only `ModelRateLimitError` and `ModelTimeoutError` as the same attempt, continuing from the last saved claim step. If those retries are exhausted, leave the claim in progress for a later dispatch. For any other failure, reset it as today and try it once more in the same dispatch; after the second failure leave it for a handler. Isolate each claim failure so other workers continue. Preserve decision and payment idempotency. Remove the model-planned queue agent, its middleware and instructions, the to-do list/table/tests, and the no-claim-ID queue CLI mode; retain the named-claim CLI command. Give each claim agent a dedicated saver/connection backed by the process's shared pool, and keep each process capped at four database connections.

- [ ] Dispatcher graph tests using a deterministic worker prove maximum active work never exceeds N, order includes in-progress and waiting claims oldest submitted first, and workers use independent claim threads.
- [ ] Retry tests verify a rate-limit/timeout retry continues the same attempt with one decision, and exhausted retry leaves the claim in progress without stopping the dispatch.
- [ ] Other-error tests verify a claim is reset and retried once in the same dispatch, then left for a handler after its second failure, while another claim completes; no claim is decided or paid twice.
- [ ] Restart and sign-off tests verify a new dispatch resumes stopped claim state, skips a claim already being resumed after sign-off, and completes work without dispatcher checkpoint state.
- [ ] Backend tests verify only one dispatch/evaluation can be running, accurate item states and record-derived run summaries, and usage/time totals scoped to the run including failed attempts.
- [ ] A repository search confirms queue-agent middleware/instructions, to-do table and no-ID `uv run -m agent` mode are removed; `uv run -m agent CLM-1001` still works.
- [ ] Tests verify each process configures at most four connections and concurrent workers wait for available connections instead of failing; `uv run pytest -q` passes.

## Phase 3: Start dispatches from the claims dashboard

Add an agent-service endpoint to start a dispatch or evaluation. The service must accept the request immediately, reject a concurrent run with HTTP 409, create the run through backend operations, and work in the background. On startup, it marks any persisted dispatch or evaluation still running as stopped. The backend makes the service request without writing setup data the service needs first. Dashboard calls the service only through the backend; claim-agent tools cannot start runs. If the service is unavailable, the backend returns a clear unavailable response and the dashboard reports it to the handler.

On the queue page, add an N selector constrained to 1–25 and defaulted to 3, plus a start-dispatch action. Display the active or most recent dispatch's claims and statuses. Once finished, show a summary derived from stored claim records: approvals, declines, referrals, payouts waiting for sign-off, handler cases, and claims left in progress. Show the run's model cost and active work time.

- [ ] Agent-service tests verify immediate acceptance, background dispatch, 409 for a second start, and startup recovery marking active dispatches/evaluations stopped.
- [ ] Backend tests verify N validation, service unavailable handling, no pre-request setup writes, service handoff through the backend, and refusal while a run is active.
- [ ] Dashboard tests verify N defaults to 3 and only accepts 1–25, sends the chosen N, displays item progress, record-derived summary, cost and time, handles service unavailability, and does not expose a direct service URL.
- [ ] E2E tests verify starting a dispatch reaches the port-8003 stand-in with N and renders its run state and final summary without calling a model.
- [ ] Windows `npm run dev` starts all required services successfully; `npm run check:ts` and `npm run e2e` pass.

## Phase 4: Evaluation copies and answer-key isolation

Extend seeding to store held-out claims outside the operational queue and handler decisions in dedicated answer-key tables. Ensure no claim operation reads or returns those decisions. Implement whole and `tiny` evaluations over the queue evaluation set or held-out set as requested. Each evaluation uses its own copies, each with a new ID written to the evaluation record; it runs through the same dispatcher and claim agent, with no sign-off path. Treat an approval waiting for sign-off as a finished evaluation result, and clear saved claim progress for evaluation copies. Stopped evaluations remain visibly stopped and never carry their copies into a dispatch. Evaluation records retain set, N, model and reasoning effort; per-claim result records retain decision, payout, reason, cost and duration. Score evaluations from backend records only; the agent service never requests labels.

- [ ] Seed tests verify held-out claims are persisted outside the queue, answer-key rows are separate and inaccessible to claim operations, and `npm run seed` resets operational data and empties evaluation/scoreboard history.
- [ ] Evaluation tests verify whole and five-claim `tiny` sets, fresh copy IDs recorded on each evaluation row, no changes to queue counts or queue claim data, and no sign-off capability for evaluation copies.
- [ ] Graph/service tests verify evaluation copies use the standard dispatcher and claim worker, approvals held for sign-off count as finished, progress/checkpoints are cleared, and an interrupted evaluation is marked stopped.
- [ ] Isolation tests verify `get_claim` on a copy does not contain handler decisions and that no decision data is requested by the agent service; sign-off attempts on evaluation copies are refused.
- [ ] Scoring unit tests compare hand-calculated examples for decision accuracy, accuracy within $1, mistake costs, straight-through rate, cost per claim, time per claim and total run time; undecided claims count as referrals.
- [ ] Backend and agent tests pass without `.env`, model calls or external services; all API operation conventions remain satisfied.

## Phase 5: Scoreboard and evaluation journeys

Add a Scoreboard page for starting evaluations with N and one of the two labelled sets, choosing whole or `tiny`. List evaluations newest first with all specified measures and run metadata. Each evaluation opens to claim comparisons showing handler decision and payout beside the agent's, emphasizing misses and linking each row to that copy's claim page. Add a service/backend flow that starts evaluations under the same single-active-run guard as dispatches. Preserve the operational claims queue and claim detail behavior.

- [ ] Dashboard tests verify evaluation controls send the selected set, size and N; evaluations list newest first with every metric and metadata; evaluation detail compares labels and agent results, highlights misses and links to copy claim pages.
- [ ] Dashboard tests verify evaluation copy detail has no sign-off form and an approval held for sign-off is shown as complete.
- [ ] E2E tests start an evaluation and verify the stand-in receives N and set; a second run start is refused while it is active.
- [ ] E2E tests create and play out an evaluation through the API, then verify the Scoreboard shows the saved evaluation and measures while the claims queue count is unchanged.
- [ ] `npm run check:ts` and `npm run e2e` pass with the deterministic service/model stand-ins.

## Phase 6: Full checks, product documentation and live verification

Update `docs/SPEC.md` queue-work and visibility sections while leaving its Rules unchanged. Update `docs/TECH_STACK.md`, `docs/PROCESS.md` (including replacing the five-claim cap with the specified N=3 and N=25 runs), `docs/CODE_STANDARDS.md` rules 10 and 13, and `docs/STATUS.md`. Document Windows commands, dispatcher behavior, service boundary, evaluation setup, scoreboard measures, model defaults and usage accounting. Run the full project checks with `.env` moved out of the way. For real-model checks, reseed once first and use the default model as required by the brief.

- [ ] `npm run check` passes without `.env`, covering Python lint, format, typing and tests, TypeScript lint, format, typing and tests, and Playwright; thresholds and rules remain unchanged.
- [ ] Following `docs/STATUS.md` on Windows starts backend, dashboard and agent service; queue and Scoreboard load and the service stand-in/live service interactions work as documented.
- [ ] After one `npm run seed`, start a dispatch at N=3, stop every process listening on port 8002 with the Windows equivalent of the brief's `kill -9` procedure, restart `npm run dev`, and start N=25. Confirm in-progress claims resume as the same attempts, remaining claims run with concurrency up to 25, and total run time is well under the sum of claim times.
- [ ] Compare claims started at N=3 and N=25 for similar per-claim work times; if they are slower, document where time goes while retaining the four-connection process limit. Confirm sign-off waits and then records payment within five seconds, with no connection exhaustion. Supabase `pg_stat_activity` shows no more than 12 `postgres` connections during dispatch.
- [ ] Run a full evaluation at N=25 and a held-out `tiny` evaluation at N=5. Confirm every measure appears and queue counts match before and after both runs.
- [ ] Use the Langfuse API to confirm claims from the N=25 dispatch are discoverable together by their run tag while retaining separate claim sessions.
