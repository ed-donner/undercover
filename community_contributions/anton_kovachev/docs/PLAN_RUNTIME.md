# Plan: the agent on AgentCore Runtime

Source: `docs/RUNTIME.md`, with the existing product and memory described in
`docs/STATUS.md` and `docs/PLAN_CUSTOMER_ITEMS_CLAIMED_MEMORY.md`. This is a
plan only; no implementation or AWS deployment is authorized by writing it.
Build the brief's four steps in order, one phase each.

## What we are building

Keep the claim graph's durable sign-off and send-back flow, run the agent as
an AgentCore app locally and on Runtime, and let the backend coordinate work
across separate Runtime sessions. Preserve both existing S3 customer-memory
stores: claim summaries and the separately indexed claimed items.

The Day 4 Lab 2 notebook was read without running its cells. Where it differs
from the brief, the brief wins. Its Part 1 still creates AgentCore Memory,
which this product does not use; its settings cell already forwards the S3
memory settings, but settings alone do not grant the role access. Lab 1's
`agentcore dev` also uses port 8080, so stop it before `npm run dev`. The
brief notes that the older course build had a `wait_for_sign_off` node and
`resume_claim` route in `week2day5-end`; this checkout already has its own
interrupt and resume paths, so adapt those rather than copying the old build.

## Starting point and decisions

- **Adapt the existing graph.** `agent/graph.py` already interrupts for
  sign-off and `backend/workflow.py` already supports rejection. The current
  `run_durable` returns early for a paid claim, however, so a paid claim with
  a pending interrupt can miss the final summary save. Check the saved
  interrupt before taking that shortcut, without replaying the payment.
- **Preserve committed payments.** Sign-off and payment remain atomic in the
  backend. A failed or uncertain agent invocation must not undo the payment or
  mark a paid claim failed merely because its resume could not be dispatched.
  Until a successful resume or reconciliation, an eligible summary may
  remain unsaved; document this gap.
- **One authoritative coordinator.** Today `agent/service.py` uses
  process-local locks and restart recovery, which cannot coordinate separate
  Runtime sessions. The backend will persist and atomically claim work, track
  heartbeats, and recover only stale work. A resumed claim is separately
  leased and may run beside a dispatch.
- **Keep the two memory lifecycles.** Summaries are queued for eligible
  approvals and declines and saved at `remember` or by reconciliation.
  Claimed items are queued after successful screening, independently of
  decision and sign-off; evaluations, flagged and unchecked claims are
  excluded. Searches remain customer-bound, approximate, verified against
  S3 objects and treated as untrusted evidence. Failed tasks remain retryable;
  no automatic historical backfill.
- **Package the real imports.** The current CDK stage copies `runtime/` and
  `agent/`, but `agent/graph.py` and `agent/improver.py` import
  `backend.pg_pool`, and the graph also imports `backend.item_memory`.
  The `runtime` group and `agent/entrypoint.py` are absent. Include the
  smallest required shared modules or refactor them without changing behavior,
  then test the staged package in isolation rather than importing from the
  repository root by accident.
- **Configuration and IAM are separate.** The notebook and CDK already
  include `AWS_REGION` and the six memory settings; validate both paths and
  avoid regressing them. `runtime/policy.json` currently includes S3,
  S3 Vectors and SageMaker statements, but contains account-specific
  resources and a duplicate vector-bucket wildcard. Replace or parameterize
  only what is needed to grant the configured prefixes, indexes and endpoint,
  with Gateway access retained. Verify synthesized policy scopes offline;
  do not assume the existing policy works.
- **No implicit AWS changes.** Use stand-ins for automated tests. Deploying,
  creating or deleting AWS resources, reseeding a real database, running a
  backfill, and paid model or live memory checks need separate authorization.
  Lab teardown can delete shared resources; never run it automatically.
- **Existing check limitations.** `docs/STATUS.md` records Playwright payout
  assertions expecting gross rather than net amounts and PostgreSQL tests
  skipped without a disposable test URL. Recheck and report actual results;
  do not lower thresholds or hide failures. The brief's live N=25 swarm
  conflicts with `docs/PROCESS.md`'s five-claim real-model cap: verify N=25
  offline with stand-ins, and keep real-model validation to at most five
  claims unless the applicable process is explicitly changed.

For each phase: add focused tests, run its checks, update
`docs/STATUS.md`, tick only verified criteria here, and commit that phase
through the existing hooks. Preserve unrelated work and never push. After the
fourth phase run `npm run check`; do live checks last and only with the
permissions above.

## Phase 1: Finish a paused approval

**Why:** A sign-off can finish in a different process after the backend has
already paid, so the graph must resume its saved interrupt and finish memory
work without making a second payment.

The implementation uses a persisted per-claim review lock across decision
recording and checkpoint acknowledgement. Review returns 409 until the
interrupt is saved. After a worker stops, the claim can be restarted with its
saved thread once its ownership is released or expires. During rollout, quiesce
older workers and verify pre-existing awaiting-review threads separately; the
new lock does not prove that their historical interrupts were saved.

Todo:

1. Trace the existing `agent/graph.py` approval, Gateway-refusal and evaluation
   paths, `backend/routes/workflow.py` dispatch, `backend/runner.py`, and
   `backend/workflow.py` transactions. Retain the current synchronous
   checkpoint durability and paid-claim idempotency.
2. Ensure over-limit approvals and Gateway-refused payments pause with a
   genuine saved interrupt; evaluation copies finish without waiting for a
   handler. Do not mistake a graph merely scheduled for the approval node for
   one already interrupted.
3. Add a background claim-resume operation whose input is only the claim ID.
   Read the thread and the handler's persisted answer from the backend, check
   the interrupt, and refuse a claim that is not paused. Allow a resume beside
   other work. Adapt the existing local service as an interim transport; Phase
   3 moves this operation to the AgentCore entrypoint.
4. On sign-off, commit the payment and updated claim before invoking the
   resume. Return that claim even on dispatch failure or timeout, log the
   warning, and do not overwrite the paid state. A successful resume finishes
   the graph and its eligible summary task; do not capture items again.
5. Add graph, API and service tests using stand-ins, including a restart
   between payment and resume, duplicate delivery, Gateway refusal, evaluation
   copy, and a pending summary task. Update the status document.

Success criteria:

- [x] `uv run pytest -o addopts='' agent/tests/test_graph.py agent/tests/test_service_resume.py backend/tests/test_workflow_api.py`
      passes, including added cases for real interrupts, refused Gateway
      payment, evaluation exclusion and an unpaused claim refusal.
- [x] Stubbed sign-off commits exactly one payment; a later resume of the
      paid, interrupted thread reaches `remember` and saves the pending
      summary without paying again. A repeated resume does not duplicate work.
- [x] A failed or timed-out resume leaves the sign-off and payment intact,
      returns the updated claim and logs a warning; the unsaved summary gap is
      recorded. Earlier item capture remains independent.
- [x] The focused tests make no model, AWS or Supabase calls. With an
      explicitly supplied disposable `POSTGRES_INTEGRATION_TEST_URL`, the
      existing PostgreSQL integration suite also checks a graph rebuilt across
      the pause; otherwise record it as unverified, not passed.

## Phase 2: Send an approval back

**Why:** A handler's review must survive process failure, be visible in the
claim history, and be taken exactly once by either a resume or a later
dispatch.

Todo:

1. Extend the claim status, database schema/migrations and API models to
   persist `sent_back` and a history of each sent-back decision, handler,
   timestamp and required note of at most 1,000 characters. Adapt the existing
   rejection endpoint and UI rather than introducing a competing flow; retain
   compatibility only where it does not weaken the new contract.
2. In one transaction enforce signed-in senior-handler authorization, reject
   evaluation copies and claims not waiting for sign-off, preserve the old
   decision, clear the current one, append the activity event, and transition
   to `sent_back`. A concurrent sign-off and send back must have one winner.
   Commit before asking the agent to resume; on call failure return the
   updated claim and leave it available for a later dispatch.
3. Add an agent-key-only atomic take operation and persisted claim lease.
   A resume or dispatch can take the sent-back claim once. Send a heartbeat
   every minute during a resume; another dispatch must leave a live lease alone
   for five minutes and recover a stale or never-taken claim. Include
   sent-back claims in dispatch discovery without duplicating waiting work.
4. Resume the saved thread with the handler identity and note from the backend.
   Clear the old decision and reset the model-call allowance before review.
   Add code-owned instructions to check the request against policy and the
   claims manual, referring when unsupported. Support repeated send-backs,
   an under-limit payment and another over-limit sign-off.
5. Update queue status, claim detail, note validation and decision history
   using existing `dashboard/components/ClaimActions.tsx`, `ClaimView.tsx`
   and their typed API. Show when the next dispatch will pick up a claim.
   Update `docs/SPEC.md` and status to match the actual behavior.
6. Add transactional race, retry, authorization, graph, dashboard and
   model-free browser tests; exercise an unavailable agent and verify no
   decision or payment is lost.

Success criteria:

- [x] `uv run pytest -o addopts='' backend/tests/test_workflow_api.py agent/tests/test_graph.py`
      passes with added tests for note bounds, authorization, evaluation and
      state refusals, repeated reviews and the sign-off/send-back race.
- [ ] Tests show a concurrent resume and dispatch take one claim once; a
      fresh heartbeat prevents dispatch takeover, while a never-taken or
      stale claim is worked by the next dispatch. Duplicate or timed-out
      delivery cannot pay twice.
- [x] The old decision, reviewer, time and note survive a new decision;
      model-call allowance resets, the code-owned policy guidance is present,
      and outcomes both below and above the approval limit follow the rules.
- [ ] Focused dashboard tests and the applicable Playwright scenario pass.
      Playwright MCP shows sent-back status and both decisions with the note
      on the claim page, including a waiting-for-next-dispatch case.
- [x] A disposable PostgreSQL concurrency test passes when its dedicated URL
      is available; otherwise its absence is reported explicitly.

## Phase 3: AgentCore app and deployment package

**Why:** Runtime expects one `/invocations` handler and a busy-aware `/ping`.
The same app and payloads locally and in AWS reduce deployment-only behavior.

Todo:

1. Add `bedrock-agentcore` to the project and create a precise `runtime`
   dependency group including the agent's real transitive imports; add `boto3`
   to the server group, update `uv.lock`, and extend Ruff and Pyright to
   `runtime/`. Add an isolated `check:runtime` to `npm run check`.
2. Create `agent/entrypoint.py` with `BedrockAgentCoreApp`, validated payloads,
   health and the existing service operations including `resume_claim`. Return
   `accepted`, `refused`, or a clear 400 as specified. Keep work functions
   separate from the transport to avoid duplicating dispatcher, evaluation
   and improver behavior.
3. Initialize once on the first request, never at import or snapshot time:
   reseed randomness on Runtime, fetch all three Identity credentials in the
   request context, validate configuration and open the checkpoint pool.
   Serialize initialization, allow retry after failure, and do not log
   credentials. Disable prepared statements for the agent's checkpoint pool
   while preserving the backend's connection requirements.
4. Register every background operation before returning and complete its
   async task in a `finally` path, including thread-start and worker failures.
   Test `/ping` while work is blocked and after success or failure. Off
   Runtime require the agent key as a bearer token except for health; on
   Runtime rely on AWS invocation authorization.
5. Replace the backend's local agent calls in `backend/runner.py` and related
   routes with one invocation adapter. Local HTTP posts the key to
   `127.0.0.1:8080/invocations` with a 10-second timeout. The Runtime route
   uses `UNDERCOVER_AGENT_RUNTIME`, one unique session ID of at least 33
   characters, no SDK retries, 5-second connect and 20-second read timeouts.
   Distinguish definite non-delivery/refusal from an ambiguous timeout or
   truncated response; never retry an uncertain start.
6. Update `npm run dev` and local agent startup to serve the AgentCore app on
   8080. Adapt the demo and durable e2e stand-ins to the new invocation and
   ping contract, so offline tests never reach AWS or a real model.
7. Fix staging so the zip contains the entrypoint, agent and the minimal
   shared project imports it needs, with no tests, eval data or secrets. Test
   an import from the staged directory with only the locked `runtime` group,
   not the repository root or the full development environment.
8. Retain and validate the notebook/CDK forwarding of `AWS_REGION`, the five
   `UNDERCOVER_MEMORY_*` settings and `UNDERCOVER_ITEM_MEMORY_INDEX`.
   Support disabled, summary-only and separate-index item configurations;
   reject partial or duplicate settings before deployment. Default the region
   to `eu-north-1` and preserve overrides.
9. Limit Runtime role permissions to the configured customer object prefixes,
   summary and item indexes, embedding endpoint and Gateway. Support any
   necessary KMS grants when encryption requires them. Use deployment-time
   resource values instead of hard-coded account names; inspect synthesized
   IAM offline and never provision memory resources. Align the Day 4 notebook
   with existing S3 memory rather than creating AgentCore Memory, preserving
   unrelated lab behavior and making teardown's scope explicit.
10. Add offline tests for initialization, operation payloads and refusals,
    authentication, ping, transport outcomes, staged package, configuration,
    IAM scopes and both memory stores, including cross-session sign-off and
    pending-task recovery. Update deployment and status documentation.

Success criteria:

- [x] `uv export --locked --only-group runtime --no-hashes --no-emit-project --no-header --no-annotate`
      succeeds, and the new `npm run check:runtime` imports `runtime.main`
      using only the runtime group and staged project files.
- [ ] Starlette `TestClient` tests prove no import/startup connections,
      one-time first-request Identity initialization with retry on failure,
      validated operations, local authentication, Runtime authorization
      boundary, and `HealthyBusy` until each worker completes or fails.
- [ ] Stubbed local and Runtime transport tests cover payloads, unique session
      IDs, bearer key only locally, refusal, connection failure, error response,
      timeout and truncated response. Ambiguous delivery changes no work state.
- [ ] Offline tests cover both memory indexes, region override, disabled and
      summary-only operation, invalid partial/duplicate settings, customer
      isolation, screening/evaluation exclusions and retryable writes. A
      sign-off resumed in another simulated session finishes summary memory
      without recapturing items or repeating payment.
- [x] Offline synthesis and policy assertions show configured object prefixes,
      both indexes and the endpoint have only required actions, retain Gateway
      access and contain no unrelated resources. Test with fixture account
      values and verify the source does not hard-code a real account.
      No actual IAM access or index compatibility is claimed from those tests.
- [x] With `npm run dev` stopped and the required local settings supplied,
      `uv run --env-file .env --isolated --only-group runtime python -m runtime.main`
      starts on port 8080; a POST of `{"operation":"health"}` to
      `/invocations` returns `{"healthy":true}`. Stop the test server after
      checking it.

## Phase 4: Backend-owned work and heartbeats

**Why:** A lock in one agent process cannot enforce a single active dispatch,
evaluation or working improvement round across Runtime sessions.

Todo:

1. Add a database-backed coordination record and short transaction with an
   atomic conditional lock/check on SQLite and PostgreSQL. Persist work kind,
   ID, start time, last heartbeat and stop reason. Maintain existing run,
   evaluation and round records rather than creating a second source of
   truth for their outcomes.
2. Move creation of dispatch/evaluation runs, improvement rounds and proposal
   reviews into the backend; commit before the agent sees their IDs. Keep
   round-created evaluations under the round's ownership and use one database
   connection per request. Preserve pause, cancellation, retry, circuit-breaker
   and configuration-version behavior where compatible with the new contract.
3. Replace start operations with `work_run`, `work_round` and
   `carry_round_on` carrying the persisted IDs. The agent checks that its
   assigned run or round is eligible, reads the saved review and no longer
   creates those records or records the review itself.
4. On definite non-delivery, error or refusal, stop the newly created run or
   round with a reason, or clear the review so it awaits another answer.
   On uncertain delivery leave the state intact and tell the handler to
   reload. Claim sign-off and send back always return their committed claim.
5. Send work heartbeats every minute. Before a new start, atomically stop
   only work silent for five minutes measured from the later of its start or
   last heartbeat. Stop a stale round's running evaluation with the round,
   never independently; show the stop reason in the dashboard.
6. Remove process-local global-work locking and startup-wide recovery. On
   failure, the agent stops only the run or round it owns. Resumed claims
   remain separately leased and can work beside a dispatch or evaluation.
7. Update backend routes, API models, dashboard run/round panels, offline
   stand-ins and e2e scenarios. Verify N=25 with a stub model and that a
   second simultaneous start is refused. Keep both memory stores usable in
   the newly isolated sessions.
8. Update `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`,
   `docs/CODE_STANDARDS.md` and `docs/STATUS.md` to reflect the built product,
   including Runtime settings, IAM prerequisites, reconciliation, limitations
   and local/Runtime invocation.

Success criteria:

- [ ] Focused backend and agent tests cover all three work kinds, simultaneous
      starts, review rollback, known delivery failure, ambiguous delivery,
      stale and fresh heartbeats, targeted failure, round-owned evaluations
      and a claim resume beside active work.
- [ ] Database tests prove exactly one concurrent start wins and that a
      handler can start new work after stale work is stopped. Run against
      SQLite and, when explicitly provided, a disposable PostgreSQL database;
      report a missing PostgreSQL check rather than claiming it passed.
- [ ] Offline e2e tests show the backend creates runs and reviews, a simulated
      N=25 dispatch works, a concurrent start gets 409, sent-back claims are
      recovered, and sign-off pays once. Playwright MCP checks the queue and
      claim pages, including decision history and stop reason.
- [ ] `npm run check` passes without `.env`, AWS, Supabase or model calls;
      if pre-existing payout assertions or any other check still fail, record
      the exact failures without weakening checks or claiming completion.
- [ ] All required documentation describes what was actually verified, and
      each phase has been committed without unrelated staged changes.

## Optional live verification, last

Only with explicit authorization, use an existing suitable test environment
and confirm the impact before any reseed. If a real-model check is approved,
reseed once only when separately authorized, limit it to five claims under
`docs/PROCESS.md`, exercise sign-off and send-back where suitable, and report
the spend and any scenarios not covered. The brief's real-model N=25 swarm
remains unverified unless the applicable cap is changed.

Only with separate deployment and live-memory authorization, check an
existing Runtime's health and a bounded claim across sessions; verify the
configured region, object prefixes, both indexes, endpoint, permissions and
pending-task recovery without exposing customer data or secrets. Record
actual results and costs; do not create, delete or backfill memory resources.
If a lab creates AWS resources when the student runs it, remind them to review
its teardown carefully and monitor costs with `uv run monitor.py`; do not run
teardown without authorization.
