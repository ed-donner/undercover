# Plan: Day 3 context, Gateway and S3 memory

Source: [CONTEXT.md](./CONTEXT.md), with the memory replacement described in
[PLAN_MEMORY_S3.md](./PLAN_MEMORY_S3.md). This plan is for review; do not
implement it until asked.

**Sidenote from the brief:** read
[`labs/week3day3.ipynb`](../labs/week3day3.ipynb), which deploys the app and
context layer, creates the Gateway and memory, and runs the agent against
them, without running it. Where the notebook and the brief differ, follow the
brief. The notebook has been read without running it for this plan.

## What this unblocks

Day 3 needs the context service and Gateway route as well as a replacement
for AgentCore Memory. This plan builds the brief's five steps in order, and
updates the Day 3 notebook alongside the memory work. It does not build Day
4 Runtime or Day 5 Copilot.

The current checkout already has a durable claim graph, atomic sign-off
payment, a separate payout calculator, knowledge tools, and a Next.js
dashboard. The brief's notes describe a different earlier build. Adapt its
intent to this code: **do not remove durable checkpoints, the existing
sign-off interrupt, or the backend's exactly-once sign-off payment**.

The notebook currently calls AgentCore Memory in Part 4, inspects it in Part
5 and deletes it in Part 6. The existing
[`week3_memory.py`](../labs/week3_memory.py) is an offline-tested prototype,
not an agent integration: it requires a handler index even for a customer-only
run and does not provide complete extraction, recovery, deletion or resource
management. Reuse its tested parts rather than assuming it is ready.

## Decisions

- **Three separate responsibilities:** keep checkpoints in Supabase; keep the
  app and context tools behind AgentCore Gateway/Policy where configured;
  store customer memory in ordinary S3 objects and index searchable customer
  facts and claim summaries in S3 Vectors. A SageMaker endpoint produces
  embeddings. Gateway, Runtime, Policy and Identity are not being replaced.
- **Preserve claim behavior:** bind each tool to the current claim and its
  customer in trusted code. The backend remains the source of truth for
  decisions, repeat-claim history and payments. Its atomic sign-off remains
  authoritative even if Gateway or memory calls fail.
- **Memory is optional but not ambiguous:** read settings when a graph is
  built. All absent means off; a partially configured or incompatible store
  is an explicit configuration error. Do not silently use AgentCore Memory.
- **Do not store raw stories or documents:** save only the brief's allowed
  structured claim and decision fields. No memory write or search tool for
  an evaluation copy, and no write for a security-screening referral.
  S3 Vectors does not extract facts: derive them in application code from
  safe fields, using the configured agent model only if needed.
- **Recover independently of payment:** use stable claim/attempt and memory
  identifiers. For eligible memory-enabled decisions, persist a pending memory
  task in the same backend transaction as the decision, so a crash between
  decision and queueing cannot lose the write. A separate bounded worker or
  retry command discovers and processes pending tasks without deciding or
  paying the claim again. Record only eligible, safe fields; exclude
  evaluation and screening-referral paths. Index records point to
  authoritative S3 objects. Version checks and reconciliation prevent stale
  or missing vectors from being presented as current memory.
- **Customer isolation needs authorization:** every query is constrained by
  the graph's customer, with returned metadata and object identity verified.
  S3 metadata filters do not authorize callers. Scope IAM to the lab's own
  buckets, index and endpoint. Day 3 does not provision a handler index or
  handler preferences.
- **Embedding contract:** start with `sentence-transformers/all-MiniLM-L6-v2`,
  384 dimensions and cosine distance, as detailed in the tutorial below.
  Pin the model revision, container, pooling and input/output contract, and
  use the same contract for writes and searches. Verify the existing endpoint
  before reuse: the earlier read-only preflight found an in-service endpoint,
  but did not establish its model, permission to invoke it, or compatibility.
  A model or preprocessing change needs a new index and reindexing. No
  resource is created, modified or deleted during planning.
- **Lab ownership and costs:** the notebook can use explicitly identified
  existing resources or create lab-owned ones when the student runs it.
  Record ownership and identifiers so teardown never deletes a borrowed
  resource. Explain endpoint idle charges, budgets and `uv run monitor.py`.
  Preserve memory for Day 4 by default; allow explicit, targeted cleanup.
- **Live-run limit:** [CONTEXT.md](./CONTEXT.md) asks for an N=25 dispatch
  over the remaining queue and an evaluation; [PROCESS.md](./PROCESS.md)
  caps a real-model run at five claims. Test N=25 with a stand-in. Do not
  run an uncapped real-model dispatch unless the process is explicitly
  changed or clarified; otherwise report that brief criterion as blocked.

## Phase 1: Tools from the Gateway

Build the two routes first using stand-ins, so the Gateway policy can protect
model tools without moving bookkeeping or weakening the existing backend
checks.

Todo:

1. Inventory the actual call sites in `agent/tools.py`, `agent/graph.py`,
   `agent/api.py` and `backend/`; map the model's existing claim, policy,
   history, payout, decision and payment operations to the brief's six
   Gateway operations. Keep direct backend bookkeeping and screening outside
   the model's Gateway tools.
2. Add a synchronous connection boundary for direct calls and signed
   streamable-HTTP MCP Gateway calls. Read `UNDERCOVER_GATEWAY_URL` at graph
   construction, sign for `bedrock-agentcore` using the active AWS region and
   credentials, and bridge the async MCP client without taking away the main
   thread's event loop. Do not create network clients at import time.
3. Wrap model tools so the model cannot choose another claim, policy or
   customer; on both routes preserve tool names, inputs and refusals. Route
   payment through the Gateway when configured and preserve the backend's
   atomic sign-off and payment invariants.
4. Add the agent-key-only hold operation for a Gateway-refused payment only
   for an approved, unpaid claim in progress. Record the Gateway refusal and
   expose its reason on the sign-off panel; a handler's sign-off pays once.
   Do not hold, resume or pay an already-paid claim again.
5. Add route and graph tests with stand-in MCP and backend clients, including
   the direct route and a refusal on each route.

Success criteria:

- [ ] Focused tests in `agent/tests/` prove both routes expose the same
  bound tools, cannot access another customer's claim, and keep bookkeeping
  on the backend route.
- [ ] Tests show a Gateway tool refusal reaches the model and claim activity
  as a refusal, and a refused unpaid payment waits for sign-off; signing off
  records one payment even after graph resume or repeated requests.
- [ ] Tests prove the no-Gateway path still handles a claim, existing
  checkpoint/rejection behavior still passes, and importing the agent makes
  no AWS or network calls.
- [ ] `uv run pytest agent/tests/test_graph.py agent/tests/test_agent.py`
  and the new focused route tests pass without AWS or a model.

## Phase 2: The context layer

Turn the seven governed files into a read-only service. Keep the app's
records authoritative while routing knowledge lookups to this service.

Todo:

1. Build a synchronous-facing, stateless FastMCP server in `context/` with
   the seven tools and exact inputs in the brief. Parse the files once per
   process, preserve source system/owner/reviewed date in answers, split
   documents into numbered sections and keep front matter out of sections.
2. Add the local `uv run -m context` entry point on port 8006 and a Lambda
   handler that can process multiple Function URL events in one process.
   Keep the Lambda Function URL IAM-protected; no context files are modified.
3. Add a `context` dependency group, isolated import check and appropriate
   lint, type and test coverage; include YAML dependencies in the server
   group if backend seeding imports YAML. Start the context service from
   `npm run dev`, with Windows-safe commands.
4. Seed plans and document versions from the governed files while preserving
   the current data and database boundaries. Replace the model's app
   knowledge operations with context tools on both routes and reduce
   `/api/agent/openapi.json` to the six operations in the brief. Keep
   instructions' document contents and update directly dependent callers.
   Bundle governed files for seeding only, not for normal app requests; keep
   the deployed app Lambda package independent of `context/`.
5. Provide the notebook's `npm run seed` entry point if needed: the current
   `package.json` has no such script and `backend/seed.py` exposes a seed
   function, not a CLI. Make the reset of queue, scoreboard and configuration
   explicit and documented; never run it during tests against a real
   database.

Success criteria:

- [ ] Tests exercise all seven tools with the real `context/` files, source
  attribution, unknown terms and missing sections; data files are unchanged.
- [ ] Two consecutive Function URL events to the Lambda handler, first
  listing and then calling tools, both succeed with a Function URL host.
- [ ] The isolated context-group import check passes and is included in
  `npm run check`; the backend server-group import remains valid.
- [ ] A test of `/api/agent/openapi.json` finds exactly `get_claim`,
  `get_policy`, `get_claim_history`, `calculate_payout`, `record_decision`
  and `pay_claim`.
- [ ] The direct-route integration test calls the actual local context
  service; no test uses AWS, an external model or a real database.

## Phase 3: A complete decision record

Make the record independently verifiable against section 14 without changing
who may sign off or how payment is made.

Todo:

1. Persist the latest calculation for each claim attempt, including its lines
   and payout, using the existing payout API and backend-owned transaction.
   Do not reuse a calculation from an earlier reset or attempt.
2. Extend the decision request and persistent record with `decided_by`,
   decision time, manual version and the attempt's calculation. The agent
   supplies its configuration version; the screening path identifies itself.
3. Reject missing or inconsistent decisions with HTTP 422 naming section 14:
   blank reason/section/maker, zero approval, nonzero decline/referral, a
   missing calculation, or an approval amount differing from the calculation.
   Preserve existing finite-number, maximum, idempotency and authorization
   checks.
4. Supply a shared test helper for existing direct approval fixtures, rather
   than weakening checks or changing their expected payouts. Cover SQLite
   offline tests and the existing opt-in PostgreSQL integration path.
5. Keep sign-off payment atomic and unique per claim. Carry calculation and
   maker through claim reads and the dashboard's typed client.

Success criteria:

- [ ] Focused API/repository tests verify each 422 and a complete approval,
  decline, referral and security referral, including the correct manual
  version and maker.
- [ ] Tests prove that a stale calculation cannot authorize a new attempt,
  an approval over the limit cannot be paid before sign-off, and repeated
  sign-off/resume produces exactly one payment.
- [ ] Existing payout, evaluation and durable graph tests pass using the
  shared fixtures; no evaluation copy can be signed off or paid.

## Phase 4: Customer memory and the Day 3 notebook

Complete the S3-backed store and connect it to the real claim graph. Update
the notebook at the same time so its exercise uses the same implementation.

Todo:

1. Check account/region availability and permissions for standard S3, S3
   Vectors and SageMaker separately. Choose or reuse an explicitly approved
   embedding endpoint; document model/version, dimension, metric, input and
   output, endpoint ownership, expected charges and required IAM actions.
   Verify actual inference only when the endpoint may be used. Treat an
   unavailable service or quota as a blocker, not as evidence of success.
2. Move or extract the reusable customer-store logic from
   `labs/week3_memory.py` into the agent package so the notebook and agent
   share it. Remove the Day 3 dependency on a handler index. Validate the
   index and embedding contract, paginate queries, verify actor isolation,
   and support object/index deletion and bounded reconciliation.
3. Store safe claim summaries and facts in customer-scoped S3 objects and
   embeddings in the customer index. Use deterministic identifiers,
   conditional/version-aware updates, and transactionally queued
   pending-work records so partial failures and restarts are recoverable.
   Provide a documented bounded retry/reconciliation entry point that
   discovers pending work after a restart. If raw source events are retained,
   expire those after seven days without expiring long-term memories. Ensure
   changed or deleted records do not return stale vectors.
4. Add the `search_memory(query)` tool only for enabled, non-evaluation
   graphs. Bind the customer in code, exclude the current claim summary and
   report AWS/model errors as refusals. Do not present an error as an empty
   successful search.
5. Schedule and persist memory only after an eligible recorded decision.
   Handle the current durable graph's sign-off/resume and already-paid
   branches explicitly: a memory retry must never re-submit the decision,
   re-trigger screening or pay again. Log a warning if a memory save fails
   and retain a way to retry it.
6. Update notebook Parts 4-6 and setup/assignment text: use S3 object and
   vector resources with SageMaker, display the actual facts and summary
   for CLM-1005, and query CUS-3005 versus CUS-3001 before CLM-1006.
   Remove AgentCore Memory create/list/retrieve/delete calls and the obsolete
   `UNDERCOVER_MEMORY_ID`; retain the Gateway, Policy and Identity exercises.
   Configure the agent's S3 settings and Gateway in `.env`, pass the deployed
   app URL to the subprocess, and restore pre-existing environment values
   safely during teardown.
7. Make notebook provisioning and teardown explicit, idempotent and
   ownership-aware. Show resource configuration without printing secrets;
   never delete a student-owned endpoint or bucket. Keep memory for Day 4
   by default, describe how to stop endpoint charges, and allow explicit
   deletion of the lab's own resources.

Success criteria:

- [ ] Offline tests cover memory off, partial settings, safe allowed fields,
  screened/evaluation exclusion, customer isolation, current-claim
  exclusion, empty results and pagination. The embedding adapter rejects
  token-level output and validates the pinned 384-dimensional contract.
- [ ] Tests cover restart, repeated saves, concurrent updates, failed
  extraction/embedding/object/index calls, independently retried pending
  work, stale/deleted vectors and model/dimension mismatch. A failed save
  leaves the original decision and payment unchanged.
- [ ] Durable graph tests cover a decision held for sign-off, sign-off paid
  once, a resumed or already-paid claim and retrying memory without a second
  decision or payment.
- [ ] `nbformat.validate` succeeds for the updated Day 3 notebook; an
  offline notebook test checks its memory setup, inspection and teardown
  against stub clients and confirms no AgentCore Memory API calls remain.
- [ ] Lab teardown identifies retained versus lab-owned resources and leaves
  borrowed resources untouched; a repeat teardown is safe with stub clients.
  Live validation is deferred to Phase 5, as the brief requires.

### Tutorial for Phase 4: SageMaker and S3 Vectors

This is the proposed notebook walkthrough, not a record of completed work.
The examples below use synthetic data. Provisioning, inference, writes and
cleanup affect AWS and may incur costs: run them only in the implementation
and live-validation stages with authorization. Do not run Alex's Terraform
or cleanup scripts against this project.

#### 1. What to borrow from Alex

The local Alex reference is
[`backend/ingest/`](../../alex/backend/ingest/), especially
[`ingest_s3vectors.py`](../../alex/backend/ingest/ingest_s3vectors.py),
[`search_s3vectors.py`](../../alex/backend/ingest/search_s3vectors.py),
[its SageMaker guide](../../alex/guides/2_sagemaker.md) and
[its S3 Vectors guide](../../alex/guides/3_ingest.md). Its flow invokes a
SageMaker endpoint with JSON, writes the returned embedding with
`put_vectors`, then embeds a query and calls `query_vectors`. Its guides
choose MiniLM, 384 dimensions and cosine distance; its SageMaker configuration
uses on-demand serverless inference, 3 GB memory and concurrency two.

Adapt rather than copy:

- Alex stores whole text in vector metadata and searches an unfiltered shared
  index. UnderCover instead stores safe, authoritative text in ordinary S3;
  vector metadata holds only the actor, kind, source ID, object key and
  version. The query must use the trusted current customer as a filter and
  independently verify every returned object.
- Alex uses random IDs; retries can create duplicates. Use stable IDs and
  versioned records, plus the durable pending-work and reconciliation
  mechanism above.
- Alex's generic `feature-extraction` container may return token-level
  `[[[...]]]` output; its helper selects the first token. A vector having 384
  numbers does **not** prove it is a sentence embedding. MiniLM's model card
  specifies attention-mask-aware mean pooling and normalization. Prefer an
  embedding-serving container that applies the model's pooling. Reject
  token-level results unless a separately verified adapter implements that
  pooling; never silently take the first token.
- Alex's cleanup searches and deletes its whole index, and its comments claim
  listing is unavailable. AWS now provides `ListVectors`; use pagination and
  explicit ownership, not a similarity query or broad index deletion.
- Do not carry over its broad SageMaker managed policy, arbitrary metadata
  merging, raw text logging, swallowed errors, hard-coded regional image, or
  unverified latency and price estimates.

#### 2. Choose the model and serving contract

| Model | Dimensions | When to consider it |
|---|---:|---|
| [`sentence-transformers/all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | 384 | **Day 3 default:** small English sentence/short-paragraph model used by Alex. Start with cosine distance and evaluate on synthetic claim-memory queries. Its model card says inputs over 256 word pieces are truncated by default. |
| [`BAAI/bge-small-en-v1.5`](https://huggingface.co/BAAI/bge-small-en-v1.5) | 384 | CPU-friendly retrieval alternative. Follow its model card's query/passages preprocessing and pooling; benchmark rather than assume it is better for claims. |
| [`Snowflake/snowflake-arctic-embed-m`](https://huggingface.co/Snowflake/snowflake-arctic-embed-m) | 768 | Larger retrieval alternative in the [Hugging Face SageMaker TEI tutorial](https://huggingface.co/docs/sagemaker/examples/sagemaker-sdk-deploy-embedding-models); follow its query-prefix instructions and compare cost and quality. |
| [`Alibaba-NLP/gte-Qwen2-7B-instruct`](https://huggingface.co/Alibaba-NLP/gte-Qwen2-7B-instruct) | Verify deployed output | The [AWS RAG tutorial](https://aws.amazon.com/blogs/machine-learning/building-enterprise-scale-rag-applications-with-amazon-s3-vectors-and-deepseek-r1-on-amazon-sagemaker-ai/) uses this SageMaker JumpStart model with a GPU. It is not the low-cost Day 3 default; confirm its dimension, preprocessing, quota and hourly cost before considering it. |

Use the same model revision, tokenizer, pooling, normalization and
query/document preprocessing for the whole life of an index. MiniLM's
model card describes mean pooling followed by normalization; configure and
verify that contract rather than relying on a container's name. Reject or
split oversized safe summaries at token boundaries instead of silently
truncating them; each searchable part must still point to its source claim.
Do not silently change a model: create a new index and re-embed the
authoritative objects, validate, switch, then clean up only approved resources.
Exact-key preferences need only ordinary S3, not embeddings or a vector index;
they are a later-day integration, not part of this phase.

#### 3. Preflight and endpoint setup

1. Select the same AWS account and region for the notebook's object bucket,
   vector bucket and endpoint. Use a configured boto3 session and STS to
   display the caller and region; check that boto3/botocore recognizes
   `s3vectors`. A service model being present does not prove the account has
   permissions, service availability or quota.
2. Separately check the deployer's permissions for creating/describing S3,
   S3 Vectors and SageMaker resources, and for passing the **specific**
   SageMaker execution role. The agent's runtime identity needs only the
   object-prefix, vector-index and endpoint permissions described below.
   Consider SCPs, bucket policies and any KMS key policy as well.
3. If an endpoint already exists, use SageMaker `describe_endpoint`, then
   `describe_endpoint_config` and `describe_model` to inspect its status,
   hosting mode, model, image and serving settings. Do not print secrets
   from container environment variables. `InService` alone is not proof
   that it is an embedding model or has the right pooling. Reuse it only
   with its owner's permission and after the synthetic inference checks.
4. Otherwise, after approval, create a lab-owned SageMaker model, endpoint
   configuration and endpoint. Prefer **on-demand serverless** for the
   sporadic lab, without provisioned concurrency. As a starting point Alex
   uses `MemorySizeInMB=3072` and `MaxConcurrency=2`; confirm quota, memory
   and cold-start behavior for the selected container. AWS documents
   serverless restrictions including no GPU, VPC configuration, network
   isolation or data capture. If those conflict with the deployment's
   security requirements, stop and choose an approved alternative.
5. For a new endpoint, use a region-appropriate, pinned CPU
   [Hugging Face Text Embeddings Inference (TEI) SageMaker container](https://aws.github.io/deep-learning-containers/tei/deployment/sagemaker/),
   with `HF_MODEL_ID=sentence-transformers/all-MiniLM-L6-v2` and an immutable
   model revision. The TEI CLI documents `REVISION`; verify the chosen
   container actually honors it, or use approved immutable model artifacts.
   The AWS TEI example demonstrates **provisioned real-time** inference,
   not this exact serverless combination: container compatibility, networking
   and quotas must be verified before treating serverless as available.
   Resolve the image for the selected region, rather than copying Alex's
   region-specific URI. Track the endpoint, configuration and model as
   lab-owned separately.
6. If serverless cannot host the approved pooled-embedding container, do not
   assume Alex's generic endpoint is equivalent. Either use a verified
   custom serverless container that implements MiniLM mean pooling, or an
   approved CPU real-time TEI endpoint following the linked AWS example.
   Real-time instances can incur charges continuously; cost-check before
   deploying and delete only lab-owned resources when finished. Do not
   silently fall back to AgentCore Memory or another provider.

For a **new lab-owned endpoint only**, this notebook cell illustrates the
three SageMaker resources. Replace the role and region-matched CPU image with
approved values. It creates billable AWS resources; it is not a preflight:

```python
import boto3

session = boto3.Session()
if not session.region_name:
    raise RuntimeError("Configure an AWS region before running this cell")
sm = session.client("sagemaker")
model_name = "undercover-memory-model"
config_name = "undercover-memory-serverless-config"
endpoint_name = "undercover-memory-endpoint"
execution_role_arn = "REPLACE_WITH_APPROVED_SAGEMAKER_EXECUTION_ROLE_ARN"
cpu_image_uri = "REPLACE_WITH_APPROVED_REGION_SPECIFIC_TEI_CPU_IMAGE_URI"

sm.create_model(
    ModelName=model_name,
    ExecutionRoleArn=execution_role_arn,
    PrimaryContainer={
        "Image": cpu_image_uri,
        "Environment": {
            "HF_MODEL_ID": "sentence-transformers/all-MiniLM-L6-v2",
            "REVISION": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        },
    },
)
sm.create_endpoint_config(
    EndpointConfigName=config_name,
    ProductionVariants=[{
        "VariantName": "default",
        "ModelName": model_name,
        "ServerlessConfig": {"MemorySizeInMB": 3072, "MaxConcurrency": 2},
    }],
)
sm.create_endpoint(EndpointName=endpoint_name, EndpointConfigName=config_name)
sm.get_waiter("endpoint_in_service").wait(
    EndpointName=endpoint_name, WaiterConfig={"Delay": 30, "MaxAttempts": 60},
)
print(sm.describe_endpoint(EndpointName=endpoint_name)["EndpointStatus"])
```

The revision is an example of a specific
[published MiniLM revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41),
not proof that this image honors `REVISION` or runs on serverless. If any
step fails, inspect the endpoint status and CloudWatch logs, track any
partially created resources, and stop; do not overwrite existing names.
The deployment role needs narrowly scoped model-artifact/image access and
the deployer needs `iam:PassRole`. Record model revision, image digest and
pooling validation before using the endpoint for customer memory.

After an endpoint is `InService`, the following **notebook cell** illustrates
the TEI request contract; set the endpoint name to the approved endpoint.
It sends only synthetic text and prints no embeddings or claim data:

```python
import json
import math
import boto3

session = boto3.Session()
if not session.region_name:
    raise RuntimeError("Configure an AWS region before running this cell")
runtime = session.client("sagemaker-runtime")
endpoint_name = "REPLACE_WITH_APPROVED_ENDPOINT"
dimension = 384

def embed(text):
    response = runtime.invoke_endpoint(
        EndpointName=endpoint_name,
        ContentType="application/json",
        Accept="application/json",
        Body=json.dumps({"inputs": text}).encode("utf-8"),
    )
    payload = json.loads(response["Body"].read())
    if not isinstance(payload, list) or len(payload) != 1:
        raise ValueError("Expected one pooled embedding")
    vector = payload[0]
    if (
        not isinstance(vector, list)
        or len(vector) != dimension
        or any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) for v in vector)
        or not any(vector)
    ):
        raise ValueError("Endpoint did not return a valid pooled 384-vector")
    return [float(v) for v in vector]

print("Embedding dimensions:", len(embed("A passport was lost on a trip.")))
```

Expected output: `Embedding dimensions: 384`. `[[[...]]]`, a different
length, an empty/zero/non-finite vector, a timeout or `AccessDenied` is a
failed preflight, not a valid vector. Separately compare the endpoint's
outputs on several synthetic sentences with a trusted reference
SentenceTransformer using the **same pinned revision**, mean pooling and
normalization; require maximum absolute component difference at most
`0.0001` and check that a related sentence ranks above an unrelated one.
If the approved container needs a different numerical tolerance, document
and justify it before use. Shape alone is insufficient. Serverless cold
starts and throttling require bounded retries and an appropriate timeout;
distinguish these from permanent permission or contract failures.

#### 4. Set up object and vector storage

1. Create or explicitly select an owned ordinary S3 bucket and an S3
   **vector bucket** in the chosen region. They are different resources:
   ordinary S3 holds JSON; `s3vectors` holds index entries. Record their
   names, region, account, encryption and whether each is borrowed or
   lab-owned. Follow organization encryption and data-handling rules.
2. Create a customer-memory index with `dataType="float32"`,
   `dimension=384` and `distanceMetric="cosine"`. A new
   `ENHANCED` index is preferred for selective customer filters; inspect
   the actual mode with `get_index` instead of assuming an older bucket's
   default. The index's dimension and metric cannot be changed in place.
   Keep `actor_id` filterable.
3. Configure the agent with the object bucket, vector bucket/index,
   endpoint, region and model contract. Decide exact environment-variable
   names when implementing Phase 4 and document them in the notebook and
   deployment guide. All absent disables memory; partial values fail
   explicitly. Do not write credentials to `.env` or notebook output.
4. Runtime IAM needs `sagemaker:InvokeEndpoint` on the chosen endpoint;
   `s3:GetObject` and `s3:PutObject` on the designated object prefix; and
   `s3vectors:PutVectors`, `s3vectors:QueryVectors` and
   `s3vectors:GetVectors` on the designated index. Filtered queries and
   `returnMetadata=True` require **both** QueryVectors and GetVectors.
   Reconciliation/cleanup additionally needs appropriately scoped
   `s3:ListBucket`, `s3:DeleteObject`, `s3vectors:ListVectors` and
   `s3vectors:DeleteVectors` where used; add the applicable KMS permissions
   if customer-managed keys are selected. Keep provisioning and deletion
   permissions off the normal runtime identity where possible.

If creating both buckets for the lab, the following cell demonstrates
region-correct creation. Replace both names with unique, approved names; it
makes AWS changes and must not be used to claim ownership of existing
buckets:

```python
object_bucket = "REPLACE_WITH_NEW_LAB_OBJECT_BUCKET"
vector_bucket = "REPLACE_WITH_NEW_LAB_VECTOR_BUCKET"
s3 = session.client("s3")
vectors = session.client("s3vectors")

bucket_request = {"Bucket": object_bucket}
if session.region_name != "us-east-1":
    bucket_request["CreateBucketConfiguration"] = {
        "LocationConstraint": session.region_name,
    }
s3.create_bucket(**bucket_request)
vectors.create_vector_bucket(vectorBucketName=vector_bucket)
print("Created lab-owned object and vector buckets")
```

For explicitly approved existing buckets, skip this cell and instead assign
their names to `object_bucket` and `vector_bucket` and initialize the two
clients as shown. Do not create the index below if reusing one: inspect it
with `get_index` and verify its contract.

The following cell illustrates index creation **only for a new,
explicitly lab-owned vector bucket**; it makes an AWS change:

```python
index_name = "undercover-customer-memory"

vectors.create_index(
    vectorBucketName=vector_bucket,
    indexName=index_name,
    dataType="float32",
    dimension=dimension,
    distanceMetric="cosine",
)
index = vectors.get_index(vectorBucketName=vector_bucket, indexName=index_name)["index"]
print(index["dimension"], index["distanceMetric"], index.get("indexMode", "unknown"))
```

Expected: dimension `384`, metric `cosine`, and the actual index mode.
An existing index must be inspected, not blindly overwritten or deleted.
If it is `CLASSIC`, AWS notes selective filters may return fewer results;
decide whether to use an approved `ENHANCED` index before running the lab.
Newer AWS query features and SDK fields must be checked against the installed
SDK and region, not assumed.

#### 5. Write and search a synthetic memory

These two illustrative notebook cells assume the preflight and index setup
above succeeded, and an **approved lab-owned** object bucket is available.
They show the API shapes, not the finished crash-safe worker. They do not
use a real claim or handler preference.

```python
import hashlib

actor = "demo-customer"
claim = "demo-claim"
text = "A traveler claimed for a lost passport during an earlier trip."
object_key = f"customers/{actor}/claims/{claim}.json"
version = hashlib.sha256(text.encode("utf-8")).hexdigest()
record = {"actor_id": actor, "kind": "claim", "source_id": claim,
          "text": text, "version": version}

s3.put_object(
    Bucket=object_bucket, Key=object_key,
    Body=json.dumps(record).encode("utf-8"), ContentType="application/json",
)
vectors.put_vectors(
    vectorBucketName=vector_bucket,
    indexName=index_name,
    vectors=[{
        "key": hashlib.sha256(f"{object_key}:{version}".encode("utf-8")).hexdigest(),
        "data": {"float32": embed(text)},
        "metadata": {"actor_id": actor, "kind": "claim", "source_id": claim,
                     "object_key": object_key, "version": version},
    }],
)
print("Synthetic object and vector written")
```

```python
result = vectors.query_vectors(
    vectorBucketName=vector_bucket,
    indexName=index_name,
    queryVector={"float32": embed("Earlier passport claims")},
    filter={"actor_id": {"$eq": actor}},
    topK=5,
    returnMetadata=True,
    returnDistance=True,
)
for hit in result["vectors"]:
    meta = hit["metadata"]
    if meta["actor_id"] != actor or meta["object_key"] != object_key:
        raise ValueError("Unexpected actor or object key")
    saved = json.loads(s3.get_object(Bucket=object_bucket, Key=object_key)["Body"].read())
    if (saved["actor_id"] != actor or saved["source_id"] != claim
            or saved["version"] != meta["version"]
            or hashlib.sha256(saved["text"].encode("utf-8")).hexdigest() != saved["version"]):
        raise ValueError("Object and index are inconsistent")
    print(saved["text"], "distance:", hit["distance"])
```

With just this sample, the query should return its text and a cosine
**distance**; smaller is closer, not a universal probability or percentage.
A real implementation reconstructs the permitted key from validated
metadata, verifies kind/source/version, excludes the current claim, handles
pagination with `nextToken`, and checks all returned records. The filter
does not authorize the caller: enforce the current customer in trusted code
and IAM. With one shared index, the service's index-level role can access
every customer's vectors, so only a trusted service may use it. If IAM-level
customer isolation is required, use separately scoped indexes and roles as
described by AWS, rather than relying on filters. Follow bounded
retry/backoff for transient errors; fail explicitly for malformed records or
authorization errors. S3 Vectors is approximate: evaluate retrieval quality
and do not claim perfect recall.

The example's object write and vector write are separate AWS operations.
An interruption between them can leave missing/stale index data; the real
graph must use the durable pending-work and reconciliation design, including
version checks and deletes. S3 object lifecycle/versioning does **not**
automatically propagate to vectors.

#### 6. Validate, troubleshoot and clean up

1. Unit-test the adapter with stubbed boto3 clients and synthetic 384-value
   vectors: expected request shapes, no text in vector metadata, bad output,
   actor mismatch, current-claim exclusion, pagination and partial failures.
   Include a token-level `[[[...]]]` response that must be refused.
2. When the live checks at the end of Phase 5 are authorized, run the
   synthetic write/query first, then the two real lab claims. Confirm an
   unrelated customer cannot retrieve the first customer's memory. Check the
   backend decision and payment remain unchanged after a forced memory
   failure, and that retry independently repairs the missing index entry.
3. For `AccessDenied`, identify whether the failing principal needs the
   endpoint, S3 object or S3 Vectors permission, and check SCP/KMS policies;
   for dimension or shape errors inspect the model, pooling and index; for
   timeouts or throttling inspect cold starts and quota. Do not print claim
   text, credentials or full vectors into logs.
4. Record the synthetic object's key and vector key. Delete only those
   recorded lab-owned test entries when appropriate; use paginated
   `ListVectors` for reconciliation, not similarity search as an inventory.
   Separately delete a lab-owned index/bucket, endpoint, endpoint
   configuration and model **only when explicitly requested**, in dependency
   order and after checking no other workload uses them. Never delete or
   modify a borrowed endpoint, bucket or index.
5. On-demand serverless scales compute to zero, but invocations, storage and
   requests still cost money; provisioned concurrency and real-time
   instances can incur idle charges. Check current regional pricing, the
   AWS billing console and `uv run monitor.py`; do not rely on Alex's
   example cost figures.

References: [SageMaker serverless inference](https://docs.aws.amazon.com/sagemaker/latest/dg/serverless-endpoints.html),
[S3 Vectors index configuration](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-indexes.html),
[metadata filtering and source alignment](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-metadata-filtering.html),
[query API and IAM requirements](https://docs.aws.amazon.com/boto3/latest/reference/services/s3vectors/client/query_vectors.html),
and [S3 Vectors limits](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-limitations.html).

## Phase 5: Claim-page activity and final verification

Show handlers what the agent used, then check the whole Day 3 flow and write
down what is actually verified.

Todo:

1. Extend the claim's activity types and typed API responses for context
   lookups, memory searches/saves and refusals. Preserve the existing
   chronological event feed and record Gateway tool names on that route.
2. Replace the existing Sources read panel with a Context used panel grouped
   by file, including source system, owner and review date. Show the complete
   decision, calculation and attribution while retaining sign-off, retry,
   reset, payment and light/dark behavior.
3. Add focused backend, agent, component and Playwright coverage. Keep all
   automated tests isolated from AWS, Supabase Auth and model services.
4. Update `SPEC.md`, `TECH_STACK.md`, `PROCESS.md`, `CODE_STANDARDS.md`,
   `STATUS.md`, `data/README.md` and `MEMORY_S3.md` for the verified result.
   Include resource setup, IAM, cost, retention, recovery and teardown, and
   what the lab must still create when run.
5. Run the full repository checks. Only after explicit resource
   authorization and a budget, perform the notebook's live Day 3 checks,
   starting with a single deliberate reseed and keeping each real-model run
   within the process limit. First check the brief's memory-off direct route;
   then, if needed, reset just the two demonstration claims for the
   memory-enabled notebook run without reseeding the whole database. Use an
   isolated memory prefix/index for the exercise. Record spend, blockers and
   cleanup results. Do not create or delete AWS resources simply to satisfy
   an offline test.

Success criteria:

- [ ] Component and backend tests cover lookup attribution, memory events,
  refusals and complete calculation/maker details; existing sign-off and
  payment tests remain green.
- [ ] Playwright against the demo/stub profile shows the Context used panel,
  decision calculation and event feed without external service calls.
- [ ] `npm run check` passes without excluding files or weakening coverage;
  the notebook memory tests run as part of the checked suite.
- [ ] With authorized live dependencies, the direct-route CLM-1005 and
  CLM-1006 runs with memory off show lookups and complete decisions on the
  claim pages.
  A stand-in N=25 dispatch and evaluation exercise orchestration; any
  uncapped live run required by the brief remains explicitly blocked until
  the process limit is resolved.
- [ ] With authorized AWS resources and a validated embedding endpoint, the
  notebook's Gateway and memory-enabled run saves CLM-1005's facts and
  summary; a new process can search them for CLM-1006, while the same search
  for CUS-3001 returns no CUS-3005 memory. Record actual results or mark this
  check blocked.
- [ ] The Day 3 notebook's final resource report distinguishes retained,
  deleted and failed cleanup; the endpoint's ongoing billing state is
  reported and spend is checked with `uv run monitor.py`.
- [ ] Update the plan checkboxes and `STATUS.md` only for checks actually
  completed. During implementation, commit each checked phase through the
  normal hook, without including unrelated staged or unstaged student work.
