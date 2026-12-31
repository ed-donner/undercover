# Week 3 S3 memory: implementation progress

The replacement is **not yet connected to the labs or the agents**. The
current notebooks still create or use AgentCore Memory. The Day 3 context
build, Day 4 runtime build and Day 5 Copilot build are not present in this
checkout; implement their integrations after those builds are available.
The updated briefs in `labs/` describe the intended replacement.

## What is available

`labs/week3_memory.py` contains a standalone, dependency-injected prototype:

- Customer facts and claim summaries, and optional handler facts, are
  stored as JSON S3 objects and indexed separately by actor type in S3
  Vectors. A vector points to its source object and text version.
- Search filters by actor, validates returned metadata and the source object,
  excludes a specified current claim, and ignores stale vector versions.
- Handler preferences are exact-key S3 objects. Updates use S3's `If-Match`
  or `If-None-Match` conditions so competing updates do not silently overwrite
  one another.
- A failed index write raises an error. If the object was saved, `reindex`
  can retry a particular record without repeating a claim decision.

This helper does not create resources or clients. The caller must pass the
object bucket, vector bucket, two distinct index names, embedding endpoint,
embedding dimension, and configured boto3 S3, S3 Vectors and SageMaker Runtime
clients. Its current embedding contract is JSON `{"inputs": "<text>"}` and
a JSON response containing one vector, `[[...]]`. It verifies the returned
dimension and finite, non-zero values. **This contract has not been validated
against the account's endpoint**; select and validate a specific
model/container and pin its version before relying on it. Use the same
embedding model and dimension for indexing and querying.

An application calling this helper must authenticate and authorize the actor
ID independently. Vector metadata filters are not authorization. Runtime IAM
must restrict access to the appropriate object prefixes, vector index and
endpoint; the prototype itself does not establish that boundary. In
particular, do not give the claim agent access to handler preferences.

The implementation does not yet include extraction, automatic discovery of
failed writes, deletion/reconciliation of stale vectors, event retention,
resource provisioning or teardown. Old vector versions may remain stored even
though search ignores them. Do not treat this prototype as a complete
persistence or deletion solution.

## Preflight and tests

The installed boto3 and botocore are `1.43.108`, and the SDK has the
`s3vectors` service model. A read-only check succeeded for STS caller
identification, SageMaker endpoint listing and S3 Vectors bucket listing. It
found an in-service SageMaker endpoint, but did not inspect its model or invoke
it. These checks do **not** prove permission to create or use the required
resources, nor that the existing endpoint is an embedding model.

Run the isolated tests and lint without calling AWS or a model:

```text
uv run --no-sync pytest -o addopts='' labs/tests/test_week3_memory.py
uv run --no-sync ruff check labs/week3_memory.py labs/tests/test_week3_memory.py
```

The tests validate request shapes against the installed botocore service
models, but use in-memory stand-ins and do not establish live service
behavior or IAM isolation.

The focused suite passed 11 tests. `npm run check` also passed, including
Python, TypeScript, component and end-to-end checks; its pytest configuration
does not include the new lab tests, so run the focused command separately.

## Remaining work

1. Select an approved embedding endpoint/model, verify its request and
   response format and cost, and check its index dimension, metric and IAM.
   A SageMaker endpoint can incur charges while idle.
2. Complete memory-write recovery, stale-vector cleanup, retention and safe,
   ownership-aware resource teardown. Verify them with offline tests and,
   when explicitly authorized, disposable AWS resources.
3. Implement the Day 3 context build from its copied brief, including
   customer memory extraction and the claim graph integration. Do not save
   screened or evaluation claims.
4. Once the Day 4 runtime and Day 5 Copilot builds exist, package and
   configure their actual runtime components, IAM policies and handler-memory
   integration. Keep Gateway, Runtime, Policy and Identity.
5. Update the Day 3-5 notebooks and shared AWS helper together with those
   integrations; validate the real lab flow and teardown before claiming the
   AgentCore Memory replacement works.

No AWS resources were created or deleted during this work. Run each lab's
teardown when using AWS and monitor spend with `uv run monitor.py`.
