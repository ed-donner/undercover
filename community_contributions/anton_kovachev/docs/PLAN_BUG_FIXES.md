# Plan: deployed application bug fixes

Source: `docs/BUG_FIXES.md`, with the current product requirements and
`docs/PROCESS.md`. This is a plan for review; it does not implement fixes or
authorize deployment, AWS resource changes, or resets of live claims.

## Implementation progress

Phases 1 and 4 are implemented and covered by the built-export Playwright
regressions. The improver client now handles missing, malformed and non-JSON
error bodies without exposing their contents; the original Runtime incident's
HTTP status/detail and the separate release failure cause are still
unavailable, so no root cause is claimed.

Reset invalidates old summary and item generations, records a cleanup outbox
entry in the reset transaction, and fences publishers with renewable backend
leases. A local reconciler and the AgentCore `reconcile_memory` operation
delete selected versioned S3 objects and S3 Vectors only; failure labels remain
visible and retryable. Reset and publisher-release routes trigger Runtime
reconciliation when configured. There is no periodic Runtime retry; operators
can invoke reconciliation again, and the local command is
`uv run -m agent.reconcile`. Older item artifacts without enough generation
metadata are left pending rather than guessed at. Runtime IAM synthesis now
includes version-specific S3 access and `ListVectors`, but live AWS behavior
has not been verified. Disposable PostgreSQL tests were skipped because
`POSTGRES_INTEGRATION_TEST_URL` is not configured.

## Findings and scope

- Claim reset in `backend/workflow.py` invalidates the claim capability and
  `backend/claims.py` removes summary `memory_tasks`, but it does not remove
  the claim's item-memory task or its S3 objects and vectors. Summary objects
  are generation-specific under `customers/<customer>/claim/<claim>/`;
  item snapshots and their manifest are under
  `customers/<customer>/items/<claim>/`. Both stores can share infrastructure
  with other claims, so resetting an entire bucket or index would erase
  unrelated data.
- The production dashboard is a Next.js static export. Claim pages pre-generate
  a fixed set of IDs and the scoreboard detail page only generates `latest`.
  `backend/main.py` falls back to the queue's `index.html` for a missing route;
  that is not necessarily a usable shell for an arbitrary dynamic Next.js
  route. Activity and progress use ordinary claim anchors, while scoreboard
  links use Next.js links. These observations identify likely routing gaps, not
  proof of the deployed failure.
- The scoreboard bullet ends mid-sentence. The plan assumes an evaluation link
  should open that evaluation's details, including links to evaluation claim
  copies. Record the actual observed behavior before choosing the fix.
- The supplied traceback ends while constructing `BackendError`; its HTTP
  status and error detail are missing. It proves an improvement evaluation's
  stop check failed while fetching its round, not why. The earlier capability
  release warning lacks a cause and may or may not be related.
- This plan interprets reset as clearing **only the selected claims'** summary
  and item memories, their relevant vectors and pending publications. Logical
  invalidation must be immediate; physical cleanup may take longer, must be
  visible as pending or failed, and must be retried. Never report physical
  cleanup as completed while it is outstanding.

## Phase 1: Reproduce and establish safe fixtures

Why: distinguish deployment-specific routing failures and missing error
details from assumptions, without changing production claims.

1. Inspect the built static export and reproduce direct navigation, reload,
   back/forward navigation and links with a local packaged dashboard served by
   the FastAPI static host. Include a normal claim, an arbitrary evaluation ID
   and an evaluation-copy claim ID that were not generated at build time.
2. Record the exact scoreboard failure, URL and browser/network response. Use
   the deployed site only for read-only inspection if needed; do not start an
   evaluation, reset a claim, or print or save credentials, tokens or customer
   data. Use isolated fixtures for all state-changing checks.
3. Inventory the summary and item task lifecycles, legacy object and vector
   keys, manifests, backfill state, worker/reconciler scheduling, publication
   fences and IAM permissions. Identify objects and vectors that might be
   orphaned, including artifacts written by an in-flight publisher.
4. Obtain the complete sanitized exception message and the separate release
   warning details from logs if available. Reproduce relevant HTTP responses
   with mocked backend clients; investigate authentication, lease ownership,
   service/network failures and malformed error responses only as supported by
   evidence. Do not equate the prior Gateway policy failure with this error.

Success criteria:

- [x] Reproduction tests record expected versus actual route, page content and
  response for each reported navigation failure against the static host.
- [x] A test fixture demonstrates that reset leaves selected claim memories or
  pending item state behind, without accessing AWS.
- [x] The actual exception status/detail and release failure are recorded
  safely, or explicitly marked unavailable; no unverified cause is asserted.
- [x] No production state, AWS resources or unrelated local changes are
  modified; no credentials appear in tests, logs or the plan.

## Phase 2: Fence reset and queue memory cleanup

Why: database transactions cannot atomically delete S3 data, and an in-flight
publisher must not restore a reset claim's memories.

1. Design a durable per-claim reset generation/tombstone and cleanup outbox,
   persisted in the same transaction as single or bulk reset and capability
   invalidation. Capture the old summary and item generations, customer
   identity and cleanup metadata before deleting or replacing task rows.
   Preserve existing all-or-nothing validation for a bulk request.
2. Fence summary and item reads, publication, acknowledgements and backfill
   against that generation. Old records must stop being searchable immediately
   after reset, including legacy-read fallback and delayed task completions.
   Block conflicting new publication or give new work a distinct generation so
   a delayed cleanup cannot delete it. Coordinate with in-flight external
   writes and retries: a late old-generation write must be cleaned up or
   durably discoverable and must never become visible.
3. Define observable cleanup states and authorization on the existing reset
   flow. A successful reset response must distinguish queued cleanup from
   completed cleanup; errors, absent memory configuration, and retry exhaustion
   must remain visible and recoverable, not silently report success.
4. Add database migrations and focused SQLite and disposable PostgreSQL tests
   for reset, bulk rollback, stale capabilities, repeated resets, concurrent
   reset/publication, stale task acknowledgement, backfill and legacy reads.
   Do not weaken claim ownership or checkpoint fencing.

Success criteria:

- [x] Single and bulk reset atomically invalidate only selected claims and
  persist recoverable cleanup work; an invalid bulk selection rolls back.
- [x] Old summary and item results are unavailable immediately, even when a
  pre-reset worker completes late or a legacy object exists.
- [x] Tests demonstrate that new-generation data and unselected claims are
  unaffected by delayed old-generation tasks or repeated resets.
- [x] Restarting the process preserves pending cleanup, and a handler can
  distinguish pending or failed cleanup from completed cleanup.
- [ ] Focused repository/API and disposable PostgreSQL concurrency tests pass.

## Phase 3: Delete selected memory artifacts safely

Why: physical S3 and vector deletion needs durable, scoped, idempotent retries
and cannot rely on the request process remaining alive.

1. Extend the agent memory/reconciliation path with a bounded cleanup worker
   for the outbox. Define its trigger for local and Runtime deployments, its
   restart recovery and an operator reconciliation command. Do not assume a
   Lambda request will stay alive after returning.
2. Remove only the selected claims' old summary and item objects, manifests,
   vectors and known legacy artifacts. Inventory generation-specific and
   orphaned keys before choosing the deletion algorithm, including pagination,
   vector-key derivation, S3 versioning/delete markers where applicable and
   SDK batch limits. If an artifact cannot be enumerated or safely identified,
   leave cleanup incomplete with a clear operator action.
3. Coordinate deletion with active writers and newer generations. Make each
   deletion and completion acknowledgement idempotent; keep partial failures
   pending with sanitized diagnostics and bounded retries. Preserve other
   customers, other claims, shared indexes and buckets.
4. Review the backend/agent boundary and add only necessary scoped IAM grants
   to existing deployment definitions, without provisioning or modifying AWS.
   Document cleanup progress, failures, operator recovery, costs and the
   implications of versioned buckets.

Success criteria:

- [x] Stub S3 and S3 Vectors integration tests verify exact keys for summaries,
  items, legacy data, pagination and partial failures; no unrelated key is
  deleted.
- [x] A restarted reconciler completes a partially failed cleanup without
  duplicate effects; an in-flight old publisher cannot resurrect a visible
  memory or leave an untracked artifact after cleanup is declared complete.
- [ ] A claim reset followed by a new claim run retains its new memories after
  the old cleanup finishes; selected bulk resets are independently recoverable.
- [ ] Runtime package and IAM synthesis checks pass offline; live AWS deletion
  remains explicitly unverified until separately authorized.

## Phase 4: Repair static navigation and deep links

Why: fixing links alone is insufficient if Lambda returns a queue shell or
Next.js cannot hydrate a dynamically generated detail route.

1. Read the installed Next.js static-export documentation and inspect the
   generated HTML, route payloads and static host behavior. Select a supported
   approach for arbitrary claim, evaluation and evaluation-copy IDs that works
   both with Next.js development and the existing Lambda static deployment.
   Preserve existing public URLs where feasible and explicitly handle
   trailing slashes, query strings, unknown IDs and non-page assets.
2. Update the static routing/hosting and affected links together. Preserve
   direct load, refresh, browser history and client navigation; do not mask
   missing JavaScript/assets or unknown API paths with an HTML success.
3. Add focused dashboard and backend tests and a Playwright regression against
   the **built export served by FastAPI**, not only the Next.js dev server.
   Exercise both activity and claim-progress links, scoreboard links and
   evaluation-copy claim links, plus navigation via the queue.
4. Check the pages in light and dark modes at a narrow viewport using isolated
   fixtures. Verify authentication behavior without committing credentials.

Success criteria:

- [x] Direct load and refresh of `/claims/CLM-1001` stay on that claim and show
  its details; arbitrary non-prebuilt claim IDs and evaluation copies work too.
- [x] Both Activity and Claim Progress links open the intended claim; browser
  back and forward return to the expected view.
- [x] A scoreboard evaluation link opens the correct evaluation, survives
  refresh, and its comparison claim link opens the correct copy.
- [x] Unknown API routes return JSON 404; missing assets are not replaced with
  the queue HTML; unknown claim/evaluation IDs show an appropriate error.
- [x] Static-export Playwright, relevant component and backend tests pass.

## Phase 5: Diagnose and fix improvement evaluation failure

Why: the incomplete traceback does not justify changing authentication,
ownership or retry behavior without a reproduced failure.

1. Follow `agent/improver.py` into `execute_evaluation`,
   `agent/service.py::_should_stop`, `ImproverApi.get_round`, and the backend
   round route. Reproduce the observed status and detail, when available, and
   investigate the separate capability-release warning independently.
2. Add focused tests for the proven failure and for safe handling of backend
   error responses, including absent or malformed error bodies. Preserve the
   original status and useful sanitized diagnostic context; do not log keys,
   lease tokens, customer text or raw sensitive response bodies.
3. Fix the demonstrated underlying cause at its source. Preserve work and
   claim ownership, stop/budget behavior, error reporting, bounded concurrency
   and the rule against retrying uncertain invocations. Do not convert an
   unverified failure into success or silently continue an evaluation after
   its control check fails.
4. Test recovery of a failed round, release failure diagnostics and independent
   evaluation worker behavior, including what happens to active futures and
   leases after a stop-check error. If the original cause remains unavailable,
   document the unresolved diagnosis instead of claiming it is fixed.

Success criteria:

- [x] A regression test reproduces the identified error and passes after the
  fix; if evidence is unavailable, the limitation is explicitly recorded.
- [x] Failure and release diagnostics identify the operation and status safely
  without exposing credentials or tokens.
- [ ] Stop, budget, cancellation, ownership and concurrent evaluation tests pass
  with no orphaned active work falsely reported as completed.
- [x] An isolated improvement-round integration test completes with stub
  models and backend services; no real model call is made.

## Phase 6: Integrated verification and rollout handoff

Why: these fixes cross the backend, dashboard, memory and Runtime boundaries.

1. Run targeted tests for each phase, `npm run build`, `npm run check:server`,
   `npm run check:runtime`, `npm run package:lambda`, and `npm run check`.
   Investigate failures without disabling rules or lowering coverage. Report
   any pre-existing failures separately with evidence.
2. Run the new built-export browser suite and disposable PostgreSQL tests.
   Record exact commands, results, skips and remaining limitations in
   `docs/STATUS.md`; update operational docs for reset semantics, cleanup,
   recovery and deployment coordination.
3. Commit each verified implementation phase through the pre-commit hook as
   prescribed by `docs/PROCESS.md`, without including unrelated work, saved
   notebook outputs or credentials. Do not push.
4. Prepare a separate live-validation checklist: quiesce existing workers and
   memory readers; coordinate database, backend, Gateway and Runtime versions;
   verify pending cleanup and IAM; deploy only with authorization; test using
   disposable, explicitly approved claims; inspect existing claim state before
   any retry; and restore readers only after compatibility is verified.
   Do not create or delete AWS resources as part of this plan.

Success criteria:

- [x] Full checks and packaged-dashboard browser regressions pass, or any
  blocker is documented with its exact output and scope.
- [ ] PostgreSQL concurrency cases and offline Runtime/package checks pass;
  any skipped live AWS checks are clearly identified.
- [x] `docs/STATUS.md` records tested behavior, asynchronous cleanup semantics,
  known limitations and the coordinated rollout requirements.
- [x] No live claim reset, deployment, AWS resource change or external model
  execution occurs without separate authorization.
