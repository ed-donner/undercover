# Plan: claim-agent swarm and scoreboard

Source: `docs/SWARM.md`, built to `docs/SPEC.md`,
`docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md`,
`docs/BRAND.md`, `docs/STATUS.md` and the existing durable-state
implementation.

> **Lab sidenote:** For consistency with the course, read
> `labs/week2day4.ipynb` and build the dispatcher in the same style as the
> lab. Where the lab and this brief differ, follow the brief.

No code is written until this plan is approved.

## What we are building

Replace the sequential queue agent with a model-free dispatcher that works
claims concurrently while preserving each claim's existing durable LangGraph
thread, attempt, sign-off pause and restart recovery.

The product will also record model cost and claim processing time, support
dispatches and evaluations from the dashboard, and provide a Scoreboard that
shows agreement with handler decisions, payout accuracy, mistake cost,
straight-through rate, model cost and elapsed time.

The dispatcher chooses work and controls concurrency. It never makes claim
decisions. Each claim continues to use the existing claim graph and backend
rules, including the $1,000 sign-off boundary and idempotent decisions and
payments.

## Decisions and boundaries

- **Dispatcher:** implement `agent/dispatcher.py` as a LangGraph graph with no
  model. It lists work, fans out one `Send` per claim and runs workers with
  `max_concurrency=N`.
- **Work selection:** include claims left `in_progress` and claims in
  `waiting`, ordered by oldest `submitted_on`, up to the requested cap. A
  service-resumed sign-off claim is not dispatched again concurrently.
- **Claim identity:** every claim keeps its own thread and checkpointer. The
  dispatcher never uses a shared thread or subgraph.
- **Concurrency:** N is required and bounded from 1 through 25. The default is 3. PostgreSQL/checkpointer connections remain bounded at four per process,
  and concurrent workers wait for available connections.
- **Retries:** rate-limit and timeout errors retry from the latest claim
  checkpoint. When those retries are exhausted, the claim remains
  `in_progress` for the next dispatch and does not stop the run. Other errors
  use the existing claim retry/failure behavior; the same dispatch retries
  one failed claim once and then leaves it for a handler.
- **Run ownership:** only one dispatch or evaluation runs at a time. The
  agent service owns this lock and refuses a concurrent start with HTTP 409.
- **Durability:** a dispatch does not save graph state of its own. Claim
  checkpoints and backend idempotency remain the source of truth.
- **Evaluation isolation:** evaluation copies are stored outside the queue,
  use new IDs and their own threads, cannot be signed off, and are cleared
  after evaluation. The claim agent never sees handler decisions or scores.
- **Cost and time:** record OpenRouter `usage.cost`, token usage and model
  calls with a dispatch/evaluation or no run. Claim work time excludes time
  waiting for handler sign-off.

## Implementation progress

The first implementation slice is complete: the default model is
`openai/gpt-6-luna` with low reasoning effort, model usage and active claim
timing are persisted idempotently, run context is carried through the agent
API and Langfuse events, and the model-free dispatcher fans out durable claim
workers with a 1-25 concurrency bound. The backend and queue page expose
dispatch start/current-run operations, and the agent service rejects a second
active dispatch.

Evaluation isolation, scoreboard metrics, stop/restart recovery orchestration,
connection-limit validation and live swarm validation remain to be implemented
in the later phases below.

The evaluation and scoreboard slice is now implemented: answer keys are seeded
into dedicated tables, evaluation copies use new claim IDs and are excluded
from the live queue and dispatcher, scoring metrics are calculated from
persisted comparison records, evaluation-copy sign-off and payment are blocked,
and the dashboard has Scoreboard list, detail and claim-comparison pages. The
remaining Phase 4 work is wiring the live agent service through all evaluation
stop/recovery paths and validating real whole/tiny runs.

- **API contract:** every operation has an `operation_id`, one-line docstring
  and required inputs only. No model is used to select claims or summarize a
  run.
- **Testing:** tests use stub models and stand-in services. Normal checks do
  not read `.env`, contact Supabase, call OpenRouter or call Langfuse.

## Data and API shape

The implementation should preserve existing repository boundaries while
adding explicit records for:

- dispatches/runs: ID, status, requested concurrency, model, reasoning effort,
  start/end time, cost, duration, summary and failure/stop reason;
- run claims: run ID, claim ID, attempt number, status, retry count, start/end
  time, cost, duration, failure reason and final outcome;
- model usage: run ID, claim/evaluation ID, model call ID, input/output
  tokens, cost and timestamp;
- evaluation sets and copies: set label, source claim ID, copy ID, `tiny`
  flag, status and cleanup state;
- evaluation results: handler decision/payout, agent decision/payout/reason,
  cost, duration, version/model information and claim outcome;
- evaluation metrics: decision accuracy, payout accuracy, mistake cost,
  straight-through rate, model cost per claim, time per claim and whole-run
  time.

Candidate operations, following existing names where implemented:

| Area              | Operations                                                                                                          |
| ----------------- | ------------------------------------------------------------------------------------------------------------------- |
| Service           | `POST /api/dispatches`, `GET /api/dispatches/current`, `GET /api/dispatches/{id}`, `POST /api/dispatches/{id}/stop` |
| Dispatch claims   | `GET /api/dispatches/{id}/claims`, `GET /api/dispatches/{id}/activity`                                              |
| Evaluations       | `POST /api/evaluations`, `GET /api/evaluations`, `GET /api/evaluations/{id}`, `POST /api/evaluations/{id}/stop`     |
| Evaluation claims | `GET /api/evaluations/{id}/claims`, `GET /api/evaluations/{id}/claims/{claim_id}`                                   |
| Usage             | Existing claim model-usage operation extended with run/evaluation IDs                                               |
| Scoreboard        | Evaluation and metric reads used by the Scoreboard page                                                             |

Exact paths should reuse existing route modules and operation naming rather
than introduce duplicate endpoints.

## Phase 1: default model, cost and time instrumentation

Make one claim run measurable before introducing concurrency.

Todo:

1. Read `MODEL_NAME` at run time and set the default to
   `openai/gpt-6-luna` with low reasoning effort. When `MODEL_NAME` is set,
   use that model with no reasoning effort and record it as `none`.
2. Add typed model-usage and claim-timing records. Record every model reply's
   input tokens, output tokens, cost, model, start/end time and attempt.
3. Propagate a run context through the claim graph and backend API without
   exposing scores or handler decisions to the claim agent.
4. Measure claim work time around graph execution and exclude time from an
   interrupt until its handler sign-off resumes execution.
5. Keep failed attempts and their usage in the owning dispatch/evaluation
   totals. Preserve idempotency when a callback or checkpoint is replayed.
6. Add a model-free usage stub and deterministic clock for tests.
7. Update Langfuse metadata/tags so each claim trace can later be grouped by
   dispatch or evaluation.

Success criteria:

- [ ] A stub claim run records the configured model, reasoning effort, token
      counts, cost and work duration exactly once per model reply.
- [ ] `MODEL_NAME` changes the model without code changes; the default is
      `openai/gpt-6-luna` with low effort.
- [ ] A claim waiting for sign-off does not include handler wait time in its
      work duration, while resumed work adds only active processing time.
- [ ] Failed attempts appear in run totals and do not create duplicate
      decisions or payments when resumed.
- [ ] Usage and timing records remain available when no dispatch/evaluation is
      attached.
- [ ] Focused Python tests, Ruff and Pyright pass with at least 80% coverage.

## Phase 2: model-free dispatcher and resilient worker

Replace the sequential queue agent with a bounded concurrent dispatcher.

Todo:

1. Implement `agent/dispatcher.py` as a LangGraph graph with a list-work node,
   `Send` fan-out and a worker node. Pass N through configuration and set
   `max_concurrency=N`.
2. Add one harness function that receives a claim ID and run ID, starts or
   resumes the durable claim graph, and is the only dispatcher-to-claim-agent
   integration point.
3. Select `in_progress` claims first, then `waiting` claims, both oldest
   submitted first. Skip claims already being resumed after sign-off.
4. Add LangChain `RetryPolicy` for `ModelRateLimitError` and
   `ModelTimeoutError`. Let those errors escape the harness so the graph
   retries from the saved checkpoint.
5. Add retry exhaustion handling that leaves rate-limited/timed-out claims
   `in_progress` without stopping other workers. For other failures, retry a
   claim once in the same dispatch, then leave it for a handler.
6. Replace the queue agent, queue middleware, queue instructions and
   `write_todos` path. Preserve `uv run -m agent CLM-1001` for one-claim work
   and remove the no-claim queue command.
7. Add agent-service dispatch/evaluation entry points. The service returns
   immediately, refuses a concurrent run with 409, and works in the
   background.
8. On service startup, mark dispatches/evaluations left running as stopped and
   allow the next dispatch to resume their claims.
9. Keep the connection pool/checkpointer policy bounded and verify that
   separate claim savers do not serialize all workers on one saver.
10. Build run summaries from database records only: approved, declined,
    referred, waiting for sign-off, left for a handler and still in progress.

Success criteria:

- [ ] A stub dispatch at N=3 never has more than three claims active at once.
- [ ] A dispatch at N=25 works all eligible claims concurrently without
      sharing claim threads or duplicate decisions/payments.
- [ ] Rate-limit and timeout retries resume the same attempt and thread;
      exhausted retries leave the claim in progress and the dispatch continues.
- [ ] A non-transient failure is retried once in the same dispatch, then is
      left for a handler without stopping other claims.
- [ ] A second dispatch start returns 409 and does not create another run.
- [ ] A restarted service marks an interrupted run stopped and the next
      dispatch resumes saved claim work.
- [ ] The summary is reproducible from persisted records and contains no
      model-generated prose.
- [ ] Durable sign-off still pauses a claim, and a later sign-off resumes and
      pays it exactly once.
- [ ] Dispatcher tests cover empty queues, one claim, N=1, N=25, more claims
      than N, mixed waiting/in-progress claims and worker failures.

## Phase 3: dispatch controls and run panel

Expose dispatching from the queue page without changing existing claim
behavior.

Todo:

1. Add typed backend and dashboard clients for dispatch creation, status,
   stopping, claims, activity and summary.
2. Add a queue-page control for N from 1 to 25, defaulting to 3, with clear
   validation and an explicit confirmation before starting.
3. Add a run panel listing each dispatch claim, status, attempt, retry state,
   payout/sign-off state, cost, duration and handler follow-up.
4. Poll the current run without layout jumping. Show loading, empty, running,
   stopped, completed and service-unavailable states with next actions.
5. Refuse a start while another dispatch or evaluation runs and display the
   backend's reason.
6. Keep the existing queue counts, filters, claim links and claim detail page
   behavior unchanged. Ensure an evaluation never changes queue counts.
7. Add API integration tests and Vitest/Cypress tests for controls, status
   rendering, summary and errors.
8. Add a stand-in agent service to Playwright configuration and make it
   receive the requested N and run type without a real model.

Success criteria:

- [ ] Playwright starts a dispatch at N=3 and shows its claims progressing in
      the run panel.
- [ ] N values below 1, above 25 and invalid values are rejected visibly and
      by the backend.
- [ ] Starting a second run while one is active shows a clear refusal and
      leaves the first run unchanged.
- [ ] Stopping a run shows stopped state and preserves claim records.
- [ ] If the agent service is unavailable, the dashboard reports that
      condition rather than silently starting a run.
- [ ] Queue counts and claim details remain correct while the run panel
      refreshes.
- [ ] The stand-in receives N and the selected run type through the backend,
      never directly from the dashboard.

## Phase 4: isolated evaluations and scoring

Add evaluation copies and the Scoreboard data path.

Todo:

1. [x] Read the two evaluation sets and handler decisions through seed-only
       backend code. Store held-out claims and decisions in dedicated tables
       outside the queue.
2. [x] Create new copy IDs for evaluation claims and map each copy to its source
       claim without exposing handler decisions through ordinary claim reads.
3. [x] Add evaluation creation with set selection (`whole` or five `tiny`),
       concurrency N, model and reasoning effort. Snapshot these values at start.
4. Run evaluation copies through the same dispatcher and claim graph, but
   mark approval interrupts as finished for evaluation, clear saved progress
   afterward and prevent sign-off/payment forms.
5. [x] Keep evaluation copies out of queue and dispatch discovery. Ensure a
       stopped evaluation reports stopped and does not mutate live claims.
6. [x] Calculate the required measures from persisted records:
       `decision_accuracy`, `accuracy`, mistake cost, straight-through rate,
       model cost per claim, time per claim and whole-run time.
7. [x] Implement exact mistake costs: wrongful decline $1,500, wrongful approval
       equal to payout whether paid or not, needless referral $50, and wrong
       payout difference on a correct approval.
8. [x] Store each claim's handler and agent decision, payout, reason, cost,
       duration, status and miss classification. A non-decided claim counts as a
       referral for scoreboard measures.
9. [x] Add Scoreboard list, evaluation detail, claim comparison and linked-copy
       views. Highlight misses and show handler versus agent fields side by side.

Success criteria:

- [ ] An evaluation leaves the live queue, statuses and counts unchanged.
- [ ] Evaluation copies have new IDs, isolated threads and no sign-off form;
      handler decisions are not returned by `get_claim` for a copy.
- [ ] Whole-set and five-claim `tiny` evaluations run with the selected N and
      are marked complete or stopped correctly.
- [ ] Measures match hand-worked fixtures for correct decisions, wrong
      payouts, referrals, wrongful approvals and wrongful declines.
- [ ] Evaluation records include model, reasoning effort, per-claim cost/time
      and whole-run totals.
- [ ] A stopped evaluation does not start additional claims after its stop.
- [ ] Playwright shows evaluations newest first, opens an evaluation detail
      page, highlights misses and links each result to its claim copy.
- [ ] Scoreboard tests cover empty evaluations, undecided claims, zero
      duration, zero claims and mixed completed/stopped claims.

## Phase 5: hardening, observability and live validation

Prove concurrency, recovery, connection limits and real-run behavior.

Todo:

1. Add integration tests for concurrent dispatches, evaluation exclusion,
   sign-off during a run, service restart and idempotent callbacks.
2. Add fault-injection tests that terminate worker/service execution after
   meaningful claim boundaries, restart the service and verify same attempt,
   thread, one decision and one payment.
3. Verify process pools and PostgresSaver usage stay within four connections
   per process and no more than twelve active `postgres` connections across
   the local stack.
4. Add Langfuse run tags and confirm all claim traces in one dispatch or
   evaluation can be found by run ID.
5. Run `npm run check` with `.env` unavailable. Do not lower coverage,
   disable rules, skip tests or use `--no-verify`.
6. Update `docs/SPEC.md` queue and visibility sections without changing its
   Rules section. Update `docs/TECH_STACK.md`, `docs/PROCESS.md`,
   `docs/STATUS.md` and `README.md` with dispatcher behavior, service ports,
   run/evaluation commands, data boundaries and connection limits.
7. Reseed once before live validation. Start a dispatch at N=3, stop the
   service, restart it, then run a dispatch at N=25. Verify claims continue
   from the same attempts, held payouts remain resumable and the run is much
   shorter than serial execution.
8. Run a whole evaluation at N=25 and a five-claim held-out `tiny`
   evaluation at N=5. Confirm queue counts remain unchanged.
9. Record live cost and time and report any slowdown caused by database
   connection waiting while keeping the four-connection process budget.

Success criteria:

- [ ] `npm run check` passes end to end with offline, model-free tests.
- [ ] A stopped/restarted dispatch resumes claims with unchanged attempt and
      thread IDs and no duplicate decisions or payments.
- [ ] A sign-off completed during a dispatch pays within five seconds after
      approval and does not rerun prior claim work.
- [ ] Supabase activity shows no more than twelve active `postgres`
      connections during the N=25 dispatch.
- [ ] Langfuse finds every claim trace for the dispatch/evaluation by its run
      tag.
- [ ] The N=25 dispatch and both evaluations produce complete records,
      summaries and scoreboard metrics.
- [ ] The queue is unchanged before and after evaluations, and evaluation
      claims cannot be signed off.
- [ ] Documentation accurately describes the shipped swarm and scoreboard,
      including Windows-compatible commands and the real-run limits.
- [ ] Work is checked and committed phase by phase through the pre-commit
      hook, with no push.

## Out of scope

Changing policy wording or claim rules, real payment processing, customer
messaging, handler sign-in and configuration versioning from the improvement
brief, future security/context/runtime/copilot work, model-based claim
selection, shared claim threads, access by the claim agent to handler
decisions or scores, and any weakening of the existing data boundaries.
