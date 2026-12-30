# Plan: customer claimed-item memory

Source: `docs/CUSTOMER_ITEMS_CLAIMED_MEMORY`. Implementation is complete;
PostgreSQL and full-suite verification remain limited as noted below.

## What we are building

Keep a separate searchable memory of each item a customer has claimed, and
give the claim agent relevant items from that customer's earlier claims when
it makes a decision. The existing claim-summary S3 objects, vector index,
search and save behavior remain unchanged.

The claim record has an item's `description`, `category` and `amount`; it
does not have a separate product name, type or original retail price. Use
the description as supplied, the category as supplied and the amount as the
**claimed amount**, not an independently verified price. Name and type
searches use the description; do not invent missing product details.

Today the backend queues one summary task at decision time for eligible
non-referral claims; the agent's `remember` node or `agent.reconcile` saves
it. Item capture needs a separate lifecycle: the brief asks for items from
every processed claim, including referrals and claims waiting for sign-off,
not only those that reach the existing summary queue.

## Decisions and boundaries

- **A second index, not a change to summary memory.** Add a separately
  configured S3 Vectors index and a separate object prefix. Reuse the
  configured S3 bucket, vector bucket and SageMaker endpoint when compatible,
  but never write item vectors into the summary index. Index configuration
  must match the embedding model, dimension and distance metric. Document
  the required scoped IAM permissions and resource prerequisites; this plan
  does not authorize creating or deleting AWS resources.
- **Opt-in and compatible.** Existing summary-only configurations keep
  working unchanged. Item memory is off unless its index is configured with
  all existing memory settings; a partial item configuration is a clear error.
  When off, claims and summary memory work as before.
- **One record per item occurrence.** Save a deterministic representation of
  the full available description, category and claimed amount in an
  authoritative S3 object; embed that representation and index it with
  customer ID, claim ID, category, numeric claimed amount, object key and
  version. Include a stable per-claim item position/identity so two identical
  items remain two occurrences. Use consistent money formatting, without
  silently rounding or changing the source amount.
- **Capture after successful screening, independently of a decision.**
  Durably queue a snapshot of the structured item fields after the security
  check passes and before claim-model work. The queue is separate from the
  summary task, and is drained during the claim run and by reconciliation.
  It covers approvals, declines, ordinary referrals, sign-off waits and
  failures after screening. Screened-out claims, failed or unperformed
  screening, and evaluation copies never create or expose item memory.
  Claims without items create no item vectors. A failure to save must not
  undo a decision, cause a second payment or be reported as a successful save.
- **Safe and scoped retrieval.** Bind the customer and current claim in code,
  not to model-supplied IDs. Filter by customer and verify each vector's
  metadata and source object, including its version; exclude the current claim.
  Return the item description, category, claimed amount and source claim ID,
  not stories, documents, contact details or another customer's records.
  Treat retrieved item descriptions as untrusted customer data, not
  instructions. Claim history in the backend remains the authoritative source
  for repeat-claim rules; a similar item alone is not proof of fraud.
- **Search semantics are explicit.** Semantic text search supports product
  names and types, and category and amount appear in the indexed text. Add
  structured category and numeric amount-range filtering so price comparisons
  are not inferred from vector similarity. Do not promise exhaustive results
  from a bounded nearest-neighbor query; surface limits and distinguish an
  empty result from a failed or incomplete search.
- **Use history on every eligible claim.** Before the first decision-model
  call, perform customer-scoped retrieval using the current claim's item
  descriptions and categories, excluding its own claim, and supply the
  bounded verified results as untrusted evidence. Also expose a scoped
  search tool for follow-up queries. Instructions should tell the agent to
  consider relevant previous items and explain their relevance when material,
  while following policy and referring uncertainty to a handler. A failed
  search is visible as a warning/refusal, not as “no prior items”; it must not
  fabricate evidence or alter payment and sign-off rules.
- **“Ever” needs a safe historical backfill.** Existing S3 summaries do not
  contain the individual item records, and historical claim items cannot be
  assumed to have passed screening merely because a decision exists. Provide
  an explicitly invoked, resumable backfill that reads live claim records via
  the backend, excludes evaluation copies, and applies the same screening
  before queuing each historical claim. Never import an unscreened or flagged
  claim. Report skipped, failed and pending claims; historical coverage is
  incomplete until an operator has run and reconciled it. It may incur model
  and AWS costs, and must not change claims, decisions or payments. Do not
  run it on real data as part of implementation without separate approval.

## Phase 1: Item contract and configuration

Define the separate store and its exact data contract before changing the
claim lifecycle.

Todo:

1. Add typed item-memory configuration, enabled independently of the
   existing summary index, and validate complete settings at graph build.
   Document index compatibility, region, endpoint and least-privilege
   object-prefix and index access.
2. Define stable object and vector identities for customer, claim and item
   occurrence. Keep the original description, category and claimed amount in
   the object, plus a version used to reject stale vectors.
3. Implement object-first, idempotent writes and embedding using injected AWS
   clients, with the separate item index. Define replacement and cleanup of
   obsolete item versions and removed occurrences; ensure retries, reordered
   or duplicate items and concurrent attempts cannot silently expose stale
   records.
4. Add offline tests using stub S3, S3 Vectors and SageMaker clients; keep
   existing summary code and tests intact.

Success criteria:

- [x] With summary-only settings, existing summary save and search tests
      pass unchanged; item memory is off. Partial item settings fail clearly.
- [x] A two-item claim, including two identical occurrences, produces two
      distinct item objects and vectors in the item index with the requested
      metadata and text; no story or document is written.
- [x] Repeating a write does not create duplicate visible occurrences.
      Changed or removed items, interrupted writes and concurrent retries
      cannot return stale item content, as proven with stub clients.
- [x] Malformed or non-finite amounts and invalid embedding responses fail
      safely and remain retryable; focused Python tests and lint pass.

## Phase 2: Durable capture and recovery

Queue item snapshots after screening, independently of the existing
decision-summary tasks. Recover partial work without deciding or paying again.

Todo:

1. Add a dedicated item task/outbox and agent-key-protected backend operation
   that snapshots the claim's customer and item fields after the graph has
   passed screening. Do not accept model-supplied customer or item data.
   Preserve existing API operation metadata and authorization conventions.
2. Queue before the model runs, including claims later referred or paused;
   never queue on screening refusal, screening failure, absent screening or
   an evaluation run. Make queue creation and graph resume idempotent.
3. Save queued items during the claim run and extend `agent.reconcile` to
   drain item work as well as existing summaries without starving either
   bounded queue. Mark a task done only after all of its items are indexed;
   log failures and retain retryable work even after partial success.
4. Define and test reset/retry behavior: reset must not delete pending item
   work without recovery, and a reprocessed claim must not duplicate or
   surface stale item records. Keep summary reset behavior unchanged.
5. Add repository, API, graph and reconciliation tests on SQLite and extend
   the opt-in PostgreSQL integration test for a disposable database.

Success criteria:

- [x] Stubbed graph tests show capture for an approval, decline, ordinary
      referral, sign-off wait and an error after screening; a claim without
      items produces no vectors.
- [x] Security referrals, screening errors, missing screening and evaluation
      copies enqueue and save no items, including after reconciliation.
- [x] A failure between object write and vector indexing leaves item work
      pending; reconciliation completes it exactly once without repeating
      the decision or payment. Existing summary tasks still drain separately.
- [ ] Resume, retry, reset and duplicate submission tests preserve correct
      items and pending work; focused backend and agent tests pass. The
      PostgreSQL test passes when a disposable test URL is supplied.

## Phase 3: Search and claim-agent use

Give the agent relevant earlier items in a form it can inspect and cite,
without granting it a choice of customer.

Todo:

1. Implement customer-filtered semantic search and structured category and
   claimed-amount range search against the item index. Use supported S3
   Vectors filter and pagination capabilities, validate query bounds and
   response metadata, and read and verify each source object.
2. Return bounded, typed results with source claim ID and all item fields.
   Make truncation and failures explicit; reject cross-customer, malformed,
   missing, changed and current-claim records.
3. Add a customer-bound item search tool with required inputs and a
   deterministic pre-decision retrieval step based on the current claim's
   items. Deduplicate results by item occurrence, not description. Make
   empty-item, empty-history, disabled-memory and search-error paths explicit.
4. Update `backend/instructions.md` to treat retrieved descriptions as
   untrusted evidence and use them only when relevant, with policy wording
   and recorded claim history controlling the decision. Record searches and
   failures in the existing claim activity without exposing unrelated data.
5. Test retrieval, graph/model input and tool behavior with stand-ins,
   including category and amount boundaries, same-customer multiple claims
   and an adversarial returned description.

Success criteria:

- [x] Tests search an earlier item's description by product name and type,
      and separately filter by category and numeric amount range; each result
      includes the correct source claim and claimed amount. Limits and
      incomplete searches are reported honestly.
- [x] Tests prove another customer's records, current-claim records and stale
      or forged vector/object records never reach the model; the model cannot
      supply a customer ID.
- [x] A stub claim model receives relevant previous items before its first
      decision call; a follow-up search is available, and instructions require
      a material item's relevance in the reason without treating similarity
      as proof of fraud.
- [x] Search errors are visible as refusals or warnings, not empty history;
      disabled memory and evaluations retain their previous behavior.

## Phase 4: Safe historical backfill

Make earlier claims available without assuming their text is safe or
re-running their decisions.

Todo:

1. Add an explicitly invoked, bounded, resumable backfill over live claims
   via the backend. Exclude evaluation copies at the source, persist progress
   and make repeated runs idempotent with normal item tasks.
2. Run the existing hidden-instruction screening on each historical claim
   before capturing items; skip and report flagged claims, and report failed
   screening for a later retry. The process must not change claim status,
   decisions, payments, existing summary memories or evaluation data.
3. Document prerequisites, costs, safe batch sizing, progress and the
   reconciliation command. Describe that only successfully screened and
   indexed records are searchable; no automatic live backfill or AWS
   resource creation is authorized.
4. Add offline tests using screening and AWS stand-ins, including interrupted
   runs, repeated runs, empty claims and a screened-out claim.

Success criteria:

- [x] In a fixture with earlier and current claims, backfill saves every item
      from successfully screened live claims exactly once, and reports
      flagged, failed and pending work separately.
- [x] Restarting after a partial failure resumes safely; existing decisions,
      payments and summary objects remain unchanged, and evaluation copies
      are never scanned or indexed.
- [x] Tests make no live model, AWS or Supabase calls. Documentation does
      not claim complete historical coverage until backfill and reconciliation
      actually finish.

## Phase 5: Integration verification and handoff

Prove the two memory kinds coexist through a representative pair of claims
and document what was actually verified.

Todo:

1. Add an offline integration scenario using two claims for one customer and
   another customer's claim. Process the first, then the second; assert the
   item memory supplied to the second model contains only the first customer's
   earlier items, and summary search still returns its own summaries.
2. Verify failure/recovery and a handler-facing activity warning using the
   existing isolated demo and applicable component or Playwright tests.
   Inspect the claim page with Playwright MCP if its activity presentation
   changes.
3. Run focused Python tests, relevant UI checks and `npm run check` with the
   isolated test configuration. Never lower thresholds or disable checks;
   report existing payout-assertion failures if still present.
4. Update `docs/STATUS.md` with configuration, operation, backfill status,
   tests and any live-service limitations. Tick criteria only when checked;
   commit each implementation phase through the pre-commit hook without
   including unrelated work or pushing.

Success criteria:

- [x] The two-claim integration test verifies item and summary searches
      independently, customer isolation, current-claim exclusion and a
      material item appearing in a stubbed decision rationale.
- [x] The handler can distinguish a memory failure from no prior items; any
      changed activity UI is checked in light and dark mode.
- [ ] `npm run check` passes without live services or models; unresolved
      pre-existing failures are identified rather than hidden. Two existing
      Playwright assertions expect gross payouts rather than net payouts;
      the separately run durable suite has the same issue in one assertion.
- [x] `docs/STATUS.md` accurately reports the feature, configuration,
      historical coverage and verification. No AWS resources are created or
      deleted as part of this work.

Live verification against an existing, appropriately configured index and
endpoint is separate and requires the student's approval; it may incur
charges. If the Week 3 lab creates resources, run its teardown afterward
and monitor spend with `uv run monitor.py`.
