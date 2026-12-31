# Plan: replace AgentCore Memory in the Week 3 labs

Source: [the memory problem](../labs/week3day3_memory_PROBLEM.md). The
student has requested implementation; AWS resource creation or deletion is
not authorized by the plan itself.

## Progress

The standalone lab helper and offline tests are started, and the Day 3-5
product briefs now describe S3 memory. The notebooks and agents are not yet
integrated. The Day 3 context build and the later runtime and Copilot builds
are absent from this checkout, so their integration and live criteria remain
blocked. See [MEMORY_S3.md](./MEMORY_S3.md) for the exact capabilities,
preflight results and limitations. No phase below is complete yet.

## Goal and boundaries

Replace **AgentCore Memory**, not AgentCore Runtime, Gateway, Policy or
Identity. Preserve the exercises and the agents' decision-making, tools,
sign-off, checkpoints and model configuration. Use regular S3 objects for
exactly addressed memories and S3 Vectors with SageMaker embeddings where
semantic search is useful.

This checkout has the Day 3-5 notebooks and
[`week3day4_aws.py`](../labs/week3day4_aws.py), but not the Day 3 context,
Day 4 runtime or Day 5 Copilot builds: their briefs are not in `docs/`, there
is no runtime dependency group in `pyproject.toml`, and `runtime/` and
`agentcore/` have not yet been moved to the root. The current agent has no
AgentCore Memory implementation to replace. Notebook changes alone therefore
cannot make those end-to-end exercises work.

The lab-specific helpers and tests can be prepared on this checkout. Before
integrating a product component, the student must bring the corresponding
brief into `docs/` and approve its build; implement against the actual code
then present, without importing Ed's later build or building ahead. Day 4's
Lab 1 moves the supplied runtime and CDK files into place. If those
prerequisites remain absent, mark the affected phase blocked rather than claim
that the later labs work.

## Design decisions

| Memory | Source of truth | Retrieval and behavior |
| --- | --- | --- |
| Customer facts | S3 objects scoped to customer | S3 Vectors for semantic search across that customer's facts. |
| Claim summaries | S3 object per customer and claim | Exact lookup/listing from S3; also index summaries so a search for earlier claims can find them. Exclude the current claim from search results. |
| Handler preferences | S3 object scoped to the signed-in handler | Exact-key read on a new conversation or turn, not vector search. Store explicit preferences such as answer format; don't infer identity from user-provided text. |
| Handler facts | S3 objects scoped to the signed-in handler | Index for semantic recall if the Copilot's existing behavior needs it; keep the two handler memory kinds separate. |
| Short-lived source events, if needed for extraction or retries | S3 objects with actor, session, event ID and time | Preserve the existing seven-day **event** retention; do not silently apply that expiry to long-term facts, summaries or preferences. |

S3 Vectors is an index, not an extraction service or an authorization system.
Use the existing agent model/configuration to extract facts, summaries and
preferences at the same business boundaries as before; SageMaker provides
embeddings only. Do not copy the AWS article's DeepSeek generation endpoint,
MLflow, or large instance choice into this lab by default.

Use separate, explicitly named customer and handler vector indexes and separate
object prefixes. Each vector records its actor type, actor ID, kind, source
session/claim ID, source object key, version and timestamp. Store minimal
text, with non-filterable text fields configured at index creation if needed.
Enforce the authenticated identity in application code and in every query;
metadata filters are not access control. Scope runtime IAM policies to the
appropriate objects, indexes and embedding endpoint. Treat the course's shared
runtime role and authenticated handler checks as distinct concerns.

S3 objects are authoritative. Define stable IDs and idempotent writes so a
retry or resumed claim does not duplicate memories. Make object/index updates
recoverable: record index status, retry failed indexing and provide a bounded
reconciliation operation; do not report an indexed write as successful when
it failed. Use conditional object writes or an equivalent concurrency-safe
method for handler preference updates. Define an explicit delete/update path
for stale vectors, including overwritten or deleted source records.

Use the same pinned embedding model, preprocessing, dimension and distance
metric for writing and querying an index. An embedding model change requires
a new index and reindexing, not a mix of incompatible vectors. The exact
JumpStart model and deployment configuration must be validated in the target
region/account and priced before provisioning: the AWS blog's example is a
starting reference, not a guarantee of affordable capacity. An existing
approved SageMaker embedding endpoint may be used. S3 Vectors and SageMaker
have their own IAM, region, quota and billing requirements and may also be
restricted in this account.

Keep all resource names, region, endpoint, bucket and index identifiers
configurable; never put credentials in notebooks, source files, outputs or
commits. Preserve useful memory across the labs by default. Cleanup must use
an explicit list of resources created for this lab, never a broad name match.
Do not delete a student-supplied endpoint or bucket. Show projected and actual
cost considerations, especially that a provisioned SageMaker endpoint can
incur charges while idle. Run the lab teardown after each lab, and use
`uv run monitor.py` alongside AWS budget alerts.

## Phase 1: Verify prerequisites and agree on the concrete contract

1. Inventory all memory call sites, prompt/tool contracts, runtime packaging,
   notebook cells and teardown code in the code actually present when each
   day is built. Record the customer, claim, handler and conversation
   identifiers and the exact extraction, search and error behavior. Do not
   open held-out evaluation answers.
2. Verify S3 Vectors, standard S3 and SageMaker availability, account
   permissions, region, endpoint quota and model availability without
   creating resources. Distinguish the student's notebook credentials, the
   Runtime roles and any endpoint execution role. Check the ability to use
   S3 bucket/index operations, object operations and `InvokeEndpoint`.
3. Select an approved embedding model/version and hosting option, document
   its input/output format, dimension, metric, startup time, deployment
   requirements and estimated cost. Verify a small test inference only after
   the student authorizes use of an endpoint. Fail clearly if it is unavailable
   rather than falling back to AgentCore Memory or a different provider.
4. Finalize object keys, vector metadata and versioned record schemas, extract
   and update semantics, conflict handling and failure/retry behavior against
   the actual agent contracts. Choose the supported handling of long text
   and size limits. Settle the memory-write failure policy explicitly so a
   decided or paid claim is never repeated merely to retry a memory write.
5. Record whether any existing AgentCore data must be migrated. This account's
   Memory may be unusable; an empty store must work. Never assume old records
   can be read.

Success criteria:

- [ ] A written call-site inventory identifies the currently missing Day 3-5
  components and any changed contracts; no incompatible product build has
  been silently substituted.
- [ ] A preflight reports the region, SDK support, resource names and
  required permissions without displaying credentials or creating resources;
  access failures identify the blocked action and principal.
- [ ] The chosen endpoint/model, request and response shape, vector dimension,
  costs and ownership are documented and validated or explicitly marked
  blocked pending account access and approval.
- [ ] The design distinguishes seven-day source-event retention from
  long-term memory and specifies safe retries, deletions and reconciliation.

## Phase 2: Build and test the hybrid memory adapter

1. Add the smallest shared Python helper usable from the notebooks and the
   later agent runtime. Separate S3 object persistence, SageMaker embedding
   calls and S3 Vectors operations behind a small memory-facing interface.
   Reuse existing extraction and logging patterns when available.
2. Implement typed record schemas and deterministic scoped keys. Persist
   exact claim summaries and handler preferences in S3; build semantic
   indexes for customer facts and summaries, and handler facts where used.
   Preserve session and source identifiers for inspection and deletion.
3. Write records and embeddings with stable IDs. Handle partial failures,
   retries, pagination, list and delete operations, changed records and
   missing records. Validate the embedding output and index configuration;
   never treat access denied, malformed embeddings or provider failures as
   an empty successful result.
4. Add scoped `search_memory`, exact preference loading and notebook-friendly
   inspection operations. Use a customer filter in the vector request, verify
   returned metadata again before returning content, and exclude the current
   claim's summary. Never search all handlers for one handler's preferences.
5. Add deterministic offline tests with stub AWS clients and a stub
   extractor/embedding provider. Where live AWS differs from a stub, add an
   opt-in disposable-resource integration test; it must not run by default.

Success criteria:

- [ ] Focused tests cover exact preference reads and updates, customer
  facts/summaries, current-claim exclusion, two-customer and two-handler
  isolation, empty results and pagination.
- [ ] Tests cover repeated writes, concurrent preference changes, partial
  object/index failures, reconciliation, deletion, malformed or wrong-size
  embeddings, and explicit access-denied and endpoint errors.
- [ ] A saved fact or summary remains retrievable after constructing a new
  adapter instance; no successful retrieval depends on process-local state.
- [ ] No test calls a real model or AWS by default; focused tests and the
  repository's applicable lint and type checks pass.

## Phase 3: Change Day 3's memory exercise

1. Replace Part 4 of [`week3day3.ipynb`](../labs/week3day3.ipynb)'s Memory
   setup with explicit S3 object bucket, vector bucket/index and embedding
   endpoint configuration. Reuse explicitly named resources only after
   validating their configuration and ownership. Explain the prerequisites,
   expected costs, permissions and how to stop if they are unavailable.
2. Once the approved Day 3 product build exists, connect the claim agent's
   save and search points to the adapter without changing its decision,
   Gateway, context, payment or checkpoint logic. Retain the agent's choice
   of whether to search, the customer scope and current-claim exclusion.
3. Update notebook setup, environment propagation, inspection, wait/retry
   guidance and teardown. Show the facts and exact summary for CUS-3005 and
   CLM-1005, then the search the agent could use for CLM-1006. Explain that
   extraction/index timing and results may differ from AgentCore Memory.
4. Preserve a safe cleanup choice: remove temporary lab infrastructure only
   when explicitly selected; retaining data for later labs is the default.
   Keep ownership information needed for final cleanup even after a restart.

Success criteria:

- [ ] Notebook structure validates and the memory cells do not create or
  call AgentCore Memory.
- [ ] Offline integration tests show a finished CLM-1005 creates a customer
  summary and searchable facts, and a CLM-1006 lookup returns relevant prior
  memory without returning another customer's data or its own summary.
- [ ] With authorized disposable AWS resources and the Day 3 build, run
  Parts 4-5: inspect the saved records, demonstrate the two-customer search,
  and verify the claim decision and Gateway/Policy flow still work. Record
  the outcome; otherwise mark this live criterion blocked.
- [ ] The notebook explains how to stop endpoint charges and retain or remove
  lab-owned memory without touching student-owned resources.

## Phase 4: Connect Day 4 Runtime

1. After the approved Day 4 build and Lab 1's file move, update
   [`week3day4_aws.py`](../labs/week3day4_aws.py) and
   [`week3day4_lab2.ipynb`](../labs/week3day4_lab2.ipynb) to reuse or create
   the hybrid memory resources rather than calling `create_memory`.
   Leave Lab 1's independent Runtime and checkpoint demonstrations intact.
2. Update the actual runtime dependency group, staged code and CDK settings,
   including [`cdk-stack.ts`](../setup/setup_week3day4/agentcore/cdk/lib/cdk-stack.ts)
   or its moved counterpart. Pass non-secret bucket/index/endpoint settings
   to the runtime; add only needed S3, S3 Vectors and SageMaker permissions
   to the runtime's actual execution role, retaining Gateway access.
3. Verify claim completion, pause, sign-off and send-back still save memory
   at the correct boundary, without paying twice or losing checkpoints.
   Reconcile/retry a failed memory write independently of a claim decision.
4. Update runtime and lab teardown instructions. Default to preserving
   reusable memory for Day 5; optionally delete only lab-owned resources.

Success criteria:

- [ ] Packaging tests show the adapter and SDK dependencies are included and
  the runtime receives all required non-secret settings.
- [ ] Policy/configuration tests verify the claim runtime has the required
  scoped S3, S3 Vectors and endpoint permissions and retains Gateway access;
  it does not require AgentCore Memory permissions.
- [ ] Offline tests cover claim completion, sign-off and send-back with the
  existing payment and checkpoint invariants unchanged.
- [ ] With an authorized deployment, Day 4 Lab 2 runs a bounded claim,
  demonstrates memory after a new Runtime session, and verifies sign-off or
  send-back. Report any blocked live check rather than treating mocks as proof.

## Phase 5: Connect Day 5 Copilot and final teardown

1. After the approved Copilot build exists, integrate handler preferences
   through exact S3 reads and writes scoped to the authenticated handler.
   Preserve handler fact extraction and semantic lookup only where the actual
   Copilot needs it. Keep customer and handler records and access paths apart.
2. Update [`week3day5_lab1.ipynb`](../labs/week3day5_lab1.ipynb) to configure
   both runtimes, inspect Dana's actual stored preferences/facts and
   demonstrate the handover conversation. Don't require a vector query to
   retrieve an explicit answer-format preference.
3. Update [`week3day5_lab2.ipynb`](../labs/week3day5_lab2.ipynb) and the shared
   helper to enumerate the lab's own regular bucket, vector indexes/bucket,
   endpoint, endpoint configuration, model, associated roles/logs and any
   other resources the chosen deployment actually creates. Account for
   pagination, versions and deletion ordering. Retain existing teardown for
   the other AgentCore services.
4. Make deletion explicitly confirmed, ownership checked and idempotent.
   Externally supplied resources must be listed as retained, not deleted.
   If older AgentCore Memories exist, offer a separate explicit legacy
   cleanup; lack of permission to list them must not block cleanup of the
   replacement resources.

Success criteria:

- [ ] Tests show Dana's explicit preference is loaded by exact key after a
  fresh session and a second handler cannot read it; the claim runtime cannot
  accidentally read handler memory through its normal path.
- [ ] Tests cover both runtime configurations, policy boundaries, retained
  external resources, repeated teardown, partial teardown and pagination.
- [ ] With both approved builds and an authorized deployment, the handover
  exercise shows Dana's preference in a later conversation and preserves the
  existing confirmation-before-payment behavior.
- [ ] Final teardown reports each owned resource deleted or a specific error,
  reports retained external resources, and confirms no lab-owned endpoint is
  still running. Check AWS spend again after billing updates.

## Phase 6: End-to-end verification and handover

1. Validate notebook JSON with `nbformat`, run focused tests with stubs, then
   run the applicable repository checks, including `npm run check`. Do not
   lower thresholds or turn off checks to pass. Preserve notebook metadata and
   unrelated student outputs/edits.
2. With explicit permission and a budget, perform the live checks in lab
   order with the smallest practical test data. Exercise fresh sessions,
   failures and the teardown. Never create or delete AWS resources merely to
   make the offline suite pass.
3. Document setup, IAM/quotas, model version and dimension, exact settings,
   expected extraction differences, memory retention, ownership, cost,
   troubleshooting, optional migration, and recovery/cleanup. Update
   `docs/STATUS.md` only for completed work. Explain the remaining dependence
   on AgentCore's non-Memory services.
4. Record tests actually run and live checks blocked by missing builds,
   credentials, permissions, model capacity or cost approval. Follow the
   repository's phase-by-phase commit process only when implementation is
   requested and the worktree permits it; do not alter unrelated work.

Success criteria:

- [ ] Every modified notebook validates and the focused offline tests pass.
- [ ] `npm run check` passes without excluding files or reducing thresholds,
  or any pre-existing blocker is reported with the exact failing command.
- [ ] Live checks and cleanup are recorded with their real outcomes; no claim
  of full Day 3-5 operation is made while required builds or checks are absent.
- [ ] Documentation is sufficient to recreate, inspect, retain and safely
  clean up the lab's memory without AgentCore Memory permissions.

## AWS references

- [AWS S3 Vectors and SageMaker example](https://aws.amazon.com/blogs/machine-learning/building-enterprise-scale-rag-applications-with-amazon-s3-vectors-and-deepseek-r1-on-amazon-sagemaker-ai/)
- [S3 Vectors overview](https://aws.amazon.com/s3/features/vectors/)
- [S3 Vectors metadata filtering and isolation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-metadata-filtering.html)
- [S3 Vectors limits](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-limitations.html)
- [Boto3 QueryVectors](https://docs.aws.amazon.com/boto3/latest/reference/services/s3vectors/client/query_vectors.html):
  filtered queries returning metadata also require `s3vectors:GetVectors`.
- [Boto3 SageMaker InvokeEndpoint](https://docs.aws.amazon.com/boto3/latest/reference/services/sagemaker-runtime/client/invoke_endpoint.html)
