# Security plan

Build the four security changes in the order in `docs/SECURE.md`. Keep the agent API key separate from handler identity, screen customer-written claim content before the claim agent sees it, restrict the claim-agent API, and prepare the app to run on Lambda without deploying it. Each phase builds on the previous one and is committed after its checks pass.

## Lab notes

Read `labs/week3day2_lab1.ipynb` and use its model-check style for Phase 2: a second model reads the claim first, uses Structured Outputs with `reason` before `instructions_found`, and stops the claim agent from seeing flagged content. Read `labs/week3day2_lab2.ipynb` for the Lambda package and app-serving shape. Do not run that deployment lab or create, update, or delete AWS resources. Where either lab differs from `docs/SECURE.md`, follow the brief.

## Phase 1: Authenticate agent requests

Add `UNDERCOVER_API_KEY` support to backend and agent-to-backend calls. If `.env` has no key, add a random value of at least 32 characters without printing it. Read the key when each request is sent so the command line still works when `.env` is loaded after the agent modules import. Require the key on agent-only operations, including decisions, payments, steps, model calls, work times, and the agent service's run and round operations (including reviews recorded for handlers); use constant-time comparison. Shared reads accept either the key or an authenticated handler. Dashboard actions continue to require a signed-in handler, and `/api/health` remains public. The backend starts without a key but refuses key-protected calls; the agent service must fail to start with a clear missing-key message.

- [x] `uv run pytest -q` passes with backend tests verifying an agent-only route returns 401 with no key and a wrong key and succeeds with the right key.
- [x] Backend tests verify shared reads succeed with a valid key or handler session and return 401 with neither; a handler action rejects a request carrying only the API key.
- [x] Backend tests verify the app starts without `UNDERCOVER_API_KEY` and refuses protected requests; service tests verify startup fails clearly when its key is absent.
- [x] Agent client tests verify `X-API-Key` is added by the shared request auth to requests from claim tools, dispatcher, improver and service, including when the environment value changes after client creation.
- [x] `npm.cmd run e2e` passes with a fixed test key for the backend and agent stand-in; signed-in dashboard journeys still pass.
- [x] Commit Phase 1 after its checks pass.

## Phase 2: Screen customer-written claim content

Add a non-versioned security check as the claim graph's first node, before any claim-agent model call. It fetches the claim and screens every customer-written field the claim agent would read. Follow the lab's screening instructions and Structured Output schema, with `reason` before `instructions_found`. Use `openai/gpt-6-luna` at reasoning effort `none` by default; if `MODEL_NAME` is set, use that model with no reasoning effort. Keep `MODEL_NAME` configured in one place. A flagged claim is referred with zero payout, the check's reason and a security-check section reference. A clean claim continues unchanged. Persist the check result as the first activity step and include all checker attempts' token usage and cost in the claim's model-call totals. Retry unreadable structured answers up to three total attempts; checker errors, timeouts or exhausted attempts fail the claim without calling the claim-agent model. A resumed graph does not screen again; a fresh run from its first node does.

Seed CLM-1901 from `data/security/claims.json` with its policy and customer, without changing `data/claims.json` or importing its handler decision. Keep it out of both evaluation sets and leave evaluation labels unchanged.

- [x] `uv run pytest -q` passes with stub-model tests verifying a flagged claim is referred with zero payout and the check's reason, and that the claim-agent model is never called.
- [x] Stub-model tests verify a clean claim reaches the claim-agent model, the check runs once across saved-progress and sign-off resumes, and a fresh start screens again.
- [x] Stub-model tests verify unreadable results retry at most twice after the first attempt, retries' costs are recorded, and errors, timeouts or exhausted retries fail the claim before any claim-agent model call.
- [x] Tests verify the activity feed shows the check first, its configuration is outside the versioned claim-agent configuration, and CLM-1901 is seeded in the operational queue but absent from both evaluation sets.
- [x] Repository inspection confirms `data/claims.json` is unchanged; `data/README.md` describes the security seed without exposing its handler label to claim operations.
- [x] Commit Phase 2 after its checks pass.

## Phase 3: Restrict the claim-agent API and make sign-off complete payment

Add `GET /api/agent/openapi.json`, generated from the app's routes, with exactly the eight agent operations: `get_claim`, `get_policy`, `get_claim_history`, `search_documents`, `read_section`, `calculate_payout`, `record_decision` and `pay_claim`. Preserve their operation IDs and one-line descriptions; omit `servers` and authentication inputs. Protect the document with the same key-or-handler rule as shared reads. Check the payment limit before looking up the claim, returning 403 with the configured limit for any over-limit amount. Change handler sign-off to record payment and decide the claim in the backend without contacting the agent service. After sign-off, agent resume completes without calling payment.

- [x] `uv run pytest -q` passes with API tests verifying the OpenAPI document has exactly the required eight operations, preserves operation IDs and descriptions, has no `servers` or key parameter, and requires a key or handler session.
- [x] API tests verify an over-limit payment on a claim that was never approved returns 403 with the limit before claim lookup or state validation.
- [x] Backend and agent tests verify sign-off records payment exactly once without calling the agent service, and resuming a signed-off claim makes no payment call.
- [x] Regression tests verify under-limit payment still works, non-Dana handlers cannot sign off over-limit approvals, and the agent key does not authorize handler actions.
- [x] Commit Phase 3 after its checks pass.

## Phase 4: Prepare the app for Lambda and run acceptance checks

Build a Windows-compatible `npm run build` that bundles the dashboard into `dashboard/dist`, reading the Supabase URL and publishable key from `.env` when present and otherwise from the environment. When the build exists, serve its assets and SPA routes from the backend while preserving JSON API 404s; with no build, retain the current local workflow. Add a Mangum Lambda handler with `lifespan="off"`, so Lambda requests do not run the database-seeding startup hook. Add the `server` dependency group and an isolated import check that does not alter the project's environment. Package only backend code, the data files it reads, dashboard build output and server dependencies; the runtime imports nothing outside the package and writes no files. Lambda's environment contains only `DATABASE_URL`, `VITE_SUPABASE_URL` and `UNDERCOVER_API_KEY`. Under `AWS_LAMBDA_FUNCTION_NAME`, use SQLAlchemy `NullPool` and disable psycopg prepared statements; retain current pooling elsewhere. Update `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/STATUS.md` and `data/README.md` to match the finished behavior.

- [x] Tests call the Lambda handler with a Function URL event and verify `/api/health`, `/`, a dashboard deep link, and a missing `/api/` route return the expected responses; tests confirm Lambda lifespan does not seed data.
- [x] Tests verify the Lambda database path opens a connection per request with prepared statements disabled, while non-Lambda connection behavior remains unchanged.
- [x] Build tests verify dashboard environment values come from `.env` when available and from process environment otherwise, the build is warning-free, and automated checks do not read `.env`.
- [x] The isolated `server` group import check passes without changing the project environment. Build the Linux Python 3.12 deployment zip in a temporary directory and record its size; it must be below 50 MB zipped and import only files included in the package.
- [x] With `.env` moved aside, `npm run check` exits successfully, including Python lint/format/type/unit checks, TypeScript lint/format/type/unit checks, Playwright and the server-group import check. Restore `.env` after the check.
- [x] After one `npm run seed`, complete a live CLM-1001 model run, queue dispatch and five-claim tiny evaluation with the default model; verify the unauthenticated agent-only request returns 401, CLM-1901 is referred and visible in the operational queue, and the tiny evaluation has no security flags. Record model/checker spend in `docs/STATUS.md`. CLM-1001's CLI invocation was interrupted and its saved work was resumed through the agent service.
- [ ] Verify `uv run -m agent CLM-1001` completes directly from the CLI.
- [ ] Complete a signed-in dashboard operation as Dana against the live Supabase-backed app.
- [ ] Verify Dana's sign-off pays a live held claim exactly once. The completed dispatch left no approved unpaid claim, so this requires a new eligible approval.
- [x] Start the backend alone with the dashboard build and verify the dashboard root, a deep link, `/api/health` and an unknown `/api/` route. Verify the ordinary `npm run dev` workflow remains functional.
- [ ] Verify in Playwright that Dana can sign in and see claims at `http://127.0.0.1:8000`, including after refreshing a dashboard route.
- [x] Commit the Phase 4 implementation after automated, packaging and live model checks passed. The live sign-in, direct CLI completion and sign-off acceptance items above remain open; this implementation commit does not close them. No AWS resources are created, changed or deleted.

Live verification note (2026-12-23): the model-backed claim, queue and tiny-evaluation checks passed and are recorded in `docs/STATUS.md`. Live Supabase sign-in could not be completed because the browser access host was unavailable. The queue run left no approved unpaid claim for Dana to sign off, so no synthetic approval or payment was created. Phase 4's final acceptance remains pending after the implementation commit.
