# Tech stack

- `backend/`: FastAPI backed by PostgreSQL/Supabase through `DATABASE_URL`, using the `undercover` schema for application records and LangGraph checkpoints. SQLite is restricted to isolated offline tests and the demo fixture; it is not an application runtime backend. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Agent payment is an idempotent operation requiring the amount and current `claim_lease_token`; handler sign-off records an over-limit payment atomically.
- `agent/`: claim decisions use a synchronous LangGraph graph with a PostgreSQL checkpointer in the `undercover` schema. Claim checkpoint writes validate the current claim capability in the same transaction. The memory checkpointer is for offline tests only and does not provide that fencing. The AgentCore-compatible app serves local invocations on port 8080. The backend owns dispatch, evaluation and improvement work leases; claim workers also receive claim-specific capabilities. Both are renewed while work runs, and the backend validates them with protected writes. Claims and instructions come through the backend's API. The initial versioned claim-agent configuration defaults to OpenRouter `deepseek/deepseek-v4.1-flash` with low reasoning effort; handlers can change the versioned model through `/configuration`, and `MODEL_NAME` overrides the model when configured.
- `copilot/`: the handler-facing Copilot is a separate synchronous LangGraph graph with its own PostgreSQL checkpoint thread per conversation. It defaults to OpenRouter `deepseek/deepseek-v4.1-flash` with medium reasoning effort; `MODEL_NAME` can select another model, in which case that provider's reasoning default is used. Its AgentCore app is a separate Runtime beside the claim agent; locally it listens on loopback port 8081. The backend forwards only the signed-in handler's bearer token and never the claim agent API key.
- When `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are both set, the claim agent and Copilot emit optional Langfuse events. Copilot traces are keyed per conversation turn and reused after confirmation resume; they contain operational model/tool metadata and usage, not prompts, messages, tool data, customer/claim content, or handler credentials. Without both keys, tracing is a no-op; telemetry failures do not fail a turn.
- `dashboard/`: NextJS with AppRouter and TypeScript.
- `e2e/`: Playwright e2e tests. Cypress component tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`. The local claim-agent address is `UNDERCOVER_AGENT`, defaulting to `http://127.0.0.1:8080`; `UNDERCOVER_AGENT_RUNTIME` selects its AgentCore Runtime ARN. Copilot uses `UNDERCOVER_COPILOT`, defaulting to `http://127.0.0.1:8081`, or `UNDERCOVER_COPILOT_RUNTIME` for the Copilot Runtime ARN.

Locally the backend sends `POST /invocations` with a bearer
`UNDERCOVER_API_KEY`; Runtime invocation uses AWS authorization. The local
AgentCore app exposes `GET /ping`. The backend accepts its agent key on
agent APIs, while handler actions, including CLI batch starts, require a
signed-in handler when authentication is enabled. Gateway `pay_claim` also
requires the current `claim_lease_token`; its policy does not replace backend
ownership validation.

## Deployment

`npm run build` creates the static dashboard in `dashboard/dist`. The
FastAPI app serves that folder, including the SPA shell for client-side
routes, and returns JSON 404s for unknown `/api/` paths. `handler` in
`backend.main` is the Mangum AWS Lambda Function URL entry point.

`npm run package:lambda` exports the `server` dependency group, installs
Linux/Python 3.12 wheels, and creates `build/undercover-lambda.zip` containing
`backend/`, `data/` and `dashboard/dist/`. The Lambda environment needs
`DATABASE_URL` (Supabase transaction pooler on port 6543),
`SUPABASE_URL` (or the matching `NEXT_PUBLIC_SUPABASE_URL` public URL), and
`UNDERCOVER_API_KEY`. A plain web server runs
`uv run -m uvicorn backend.main:app --host 0.0.0.0 --port 8000`.

`agentcore/agentcore.json` defines the `agent` and `copilot` CodeZip runtimes
in one project and deploy command; the CDK sets both to platform V2. The
locked `runtime` dependency group and staged package contain each entrypoint,
the claim-agent and Copilot packages, and only the backend helpers they use.
`runtime/main.py` starts the claim agent; `runtime/copilot.py` starts the
Copilot. Runtime listens on port 8080. Locally, `npm run dev` starts the
Copilot on `127.0.0.1:8081`.

The backend uses each Copilot conversation ID as both the Runtime session ID
and the LangGraph checkpoint thread ID, so a new Runtime session can recover
the saved graph state from PostgreSQL. It retries only AgentCore's
`RetryableConflictException`, which is documented for concurrent session
lifecycle conflicts; uncertain invocation delivery is never replayed. On the
Copilot Runtime's first request, AgentCore Identity supplies only
`OPENROUTER_API_KEY` and `DATABASE_URL`. The Copilot does not retrieve or use
`UNDERCOVER_API_KEY`. Non-secret `UNDERCOVER_API`,
`UNDERCOVER_GATEWAY_URL`, `AWS_REGION`, model settings and optional
`UNDERCOVER_COPILOT_*` memory settings are read from `agentcore/.env.local`.
Runtime context calls use the configured Gateway; local Copilot can use the
direct MCP context service when no Gateway is configured.

The claim-agent role receives its Gateway and optional customer-memory
permissions. The Copilot role receives its Gateway and, only when configured,
S3 access to its handler prefix, its distinct S3 Vectors index and its
SageMaker embedding endpoint. Handler memory is separate from customer memory;
neither Runtime uses AgentCore Memory. `AWS_REGION` defaults to
`eu-north-1`. These settings and policies are synthesis-tested offline only.
See `docs/STATUS.md`: neither Runtime nor live Gateway, Supabase, S3, S3
Vectors or SageMaker behavior has been deployed or verified.

A persisted claim review lock prevents a handler from reviewing a decision
until its graph interrupt is saved. The worker releases the lock through its
fenced recovery acknowledgement; if it stops first, restarting the claim
continues its saved thread. Existing awaiting-review claims predate this
protection and need their interrupts checked during a quiesced rollout.

The capability and Gateway payment contracts require a coordinated rollout:
quiesce existing workers and readers, then coordinate the backend schema and
API, Gateway target schema, and agent/Runtime versions before resuming work.
Do not mix old workers or readers with the new contracts. Memory publication
fencing and legacy memory compatibility remain under integration; plan and
verify any required migration before re-enabling memory readers. No live AWS
validation has been completed.
