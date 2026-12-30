# Plan: security changes before UnderCover goes on AWS

Follows `docs/SECURE.md`, taking its four steps as four phases, in order,
committing at the end of each. Live checks (a real `npm run dev` or
`npm run seed` run) come last in each phase, after the automated tests pass.

Sidenote carried over from `docs/SECURE.md`: step 2's check is built in the
same style as `labs/week3day2_lab1.ipynb` (`before_agent` middleware, GPT-6
Luna at `reasoning_effort="none"`, Structured Outputs with `reason` before
`instructions_found`), and step 4's packaging follows
`labs/week3day2_lab2.ipynb` (the dashboard build, the `server` dependency
group, the zipped package, the Lambda function and its environment), without
running the lab's AWS cells. Where the lab and `docs/SECURE.md` differ,
`docs/SECURE.md` wins.

## Before phase 1: how the current build maps onto the four steps

I read every route in `backend/routes/`, `dashboard/lib/api.ts`, and every
place `agent/` calls the backend, to work out exactly which operations are
"the agent's side", which are "the dashboard's actions", and which are
genuinely both. A few of these are judgment calls the brief doesn't spell
out route by route — flagging them here so they can be checked before I
build on them.

- **The agent's own httpx client already exists**: `agent/api.py`'s
  `backend_client()`/`BackendApi._request` is the one place every agent-side
  caller (`agent/queue.py`, `agent/worker.py`, `agent/dispatcher.py`,
  `agent/service.py`, `agent/standin.py`, `agent/demo.py`, `agent/main.py`)
  sends a request from, and `agent/improver_api.py`'s `ImproverApi` shares the
  same pattern. There's no separate `agent/connection.py` in this build (the
  note in `docs/SECURE.md` describes Ed's build); I'll add the key inside
  `BackendApi._request`/`ImproverApi._request` instead, reading
  `os.getenv("UNDERCOVER_API_KEY")` on every call as the brief's note
  recommends, via one small shared helper so the two classes don't each
  duplicate the header logic.
- **Routes with no `CurrentHandlerDep` today are the agent-only set**:
  `record_decision` (claim), `record_event`, `record_claim_source`,
  `start_claim`, `mark_claim_error`, `record_recovery`, `record_model_usage`,
  `record_claim_timing`, `start_queue_run`, `record_run_activity`,
  `complete_queue_run`, `start_run_claim`, `complete_run_claim`,
  `schedule_claim_retry`, `leave_claim_for_handler`, `admit_breaker`,
  `record_breaker_failure`, `record_breaker_success`, the bare
  `start_evaluation` (`POST /api/evaluations`, which creates isolated
  copies — distinct from the dashboard's `run_evaluation` at
  `POST /api/evaluations/run`), `begin_evaluation`, `record_evaluation_result`,
  `complete_evaluation`, `create_improvement_configuration_proposal`,
  `create_improvement_recipe_proposal`, `create_improvement_evaluation`,
  `record_improvement_decision` (the improver's relay-back, distinct from
  the handler's `decide_improvement_proposal`), `set_improvement_progress`,
  `set_improvement_cost`, `conclude_improvement_round`,
  `finish_improvement_round`. I confirmed each by grepping for its caller in
  `agent/` and its absence from `dashboard/lib/api.ts`. These get the key,
  refused with a 401 without it.
- **`pay_claim` is the one exception, and only for now**: the dashboard's
  `SignOffPanel` (`dashboard/components/ClaimActions.tsx`) calls
  `api.pay(...)` directly today, as a fallback once a sign-off settles
  without a payment (the primary path in the non-durable/demo build, where
  sign-off doesn't pay by itself yet). If I make `pay_claim` key-only in
  phase 1, that fallback breaks before phase 3 fixes it. So in phase 1,
  `pay_claim` accepts the key **or** a signed-in handler, like a shared read.
  Phase 3 makes sign-off pay directly and removes the dashboard's fallback
  call, and only then does `pay_claim` tighten to key-only, matching
  "payments" in step 1's list. I'll flag this again at the start of phase 3.
- **`stop_evaluation`'s own docstring says "a handler or the agent service
  may call this"**, and `agent/service.py` calls it in its own recovery and
  budget logic as well as the dashboard. I'm treating it as shared (key or
  handler), the one write route besides `pay_claim` that isn't purely one
  side.
- **Routes the dashboard calls that aren't in step 1's explicit list of
  handler actions** — `reset_claim`/`reset_claims`, `run_agent`,
  `retry_claim`, `retry_failed_claims`, `pause_queue_run`/
  `resume_queue_run`/`cancel_queue_run` — stay exactly as they are. They're
  dashboard-triggered but the brief's list of actions needing a signed-in
  handler ("signing off a payout, starting a dispatch, an evaluation or a
  round, reviewing a proposal and changing a setting") doesn't include them,
  so I'm not extending new enforcement to routes the brief doesn't name.
- **Every `GET` route today has no auth check at all** — the brief's
  complaint that "every read is open" is literally true. Step 1 adds a
  dependency that accepts the key or a signed-in handler to every read, and
  refuses with neither. `calculate_payout` (`POST /api/payout`) is a
  calculation with no side effects and no dashboard caller today, but it's
  one of the claim agent's eight Gateway operations in step 3, so I'm
  treating it as a shared read rather than agent-only, for symmetry with its
  Gateway siblings.
- **Step 3's eight operations, by current operation ID**: `get_claim`,
  `get_policy`, `get_claim_history`, `search_knowledge` (the brief's
  "search_documents"), `get_knowledge_section` (the brief's "read_section"),
  `calculate_payout`, `record_decision`, `pay_claim`. The brief's names are
  the informal, descriptive ones from IT; the actual `operation_id`s differ
  for the knowledge pair, so the Gateway's tool names will read
  `search_knowledge`/`get_knowledge_section`, not `search_documents`/
  `read_section` — worth confirming this is fine, since nothing in our stack
  renames operation IDs after the fact.
- **`backend/database.py` doesn't use SQLAlchemy** — it's `psycopg_pool` via
  `backend/pg_pool.py`'s own bounded pool, already with `prepare_threshold=0`
  (always prepare), which is actually wrong for Supabase's transaction
  pooler on port 6543. Step 4 point 7's intent (no pooling across requests,
  no prepared statements) gets built against this existing pool, not against
  SQLAlchemy's `NullPool`, per `docs/SECURE.md`'s own note to follow intent
  over the letter where our build differs from Ed's.

Please confirm or correct these before I start phase 1; I'll build to this
reading otherwise.

## Phase 1: an API key for the agent

### Why

Every route the agent's side calls is open today, and a handler action
refuses only when auth is enabled and the handler's token is missing —
nothing stops a request with no credentials at all when auth is disabled,
and nothing stops the agent's own routes from anyone who can reach the
backend.

### Build

1. Add `UNDERCOVER_API_KEY` to `.env` (generated with
   `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`,
   never printed in a command's output we keep) if it isn't already there.
2. Add `api_key: str = ""` to `backend/settings.py`'s `Settings`, read from
   `UNDERCOVER_API_KEY` in `load_settings`.
3. Add a small module (or extend `backend/auth.py`) with:
   - `api_key_matches(request: Request) -> bool`, comparing the
     `X-API-Key` header against `settings.api_key` with
     `secrets.compare_digest`, `False` when either side is empty.
   - `AgentKeyDep`: a dependency that raises `HTTPException(401, ...)`
     unless `api_key_matches` is true. Used on every agent-only route.
   - `SharedAccessDep`: a dependency that returns an
     `AuthenticatedHandler | None` (reusing `get_current_handler`) when the
     key doesn't match, and raises `HTTPException(401, ...)` only when
     neither the key nor a valid handler token is present. Used on every
     read, on `pay_claim`, and on `stop_evaluation`.
4. Apply `AgentKeyDep` to the agent-only write routes listed above (claim
   workflow bookkeeping, usage, harness/runs bookkeeping, breakers,
   evaluation bookkeeping, improvement-round bookkeeping).
5. Replace every bare `ClaimsDep`/`HarnessDep`/etc.-only signature on a
   `GET` route with `SharedAccessDep` alongside it (the dependency is called
   for its side effect of raising; the reads themselves don't need the
   returned value). Apply the same to `pay_claim` and `stop_evaluation` in
   place of their current `CurrentHandlerDep`.
6. Leave every route in step 1's explicit handler-action list
   (`start_dispatch`, `start_evaluation`/`run_evaluation`,
   `start_improvement_round`, `stop_improvement_round`,
   `decide_improvement_proposal`, `create_configuration_version`,
   `create_recipe_version`, `update_settings`, `sign_off_claim`,
   `reject_sign_off`) exactly as they are: `CurrentHandlerDep` already
   refuses a request with no handler token when auth is enabled, and the
   `X-API-Key` header never satisfies that dependency, so "refuses a
   request with only the key" is already true here — add tests to prove it
   rather than changing code.
7. `GET /api/health` stays untouched (no dependency at all).
8. In `agent/api.py`, factor the request-sending logic so both
   `BackendApi._request` and `ImproverApi._request` attach
   `X-API-Key: os.getenv("UNDERCOVER_API_KEY", "")` to every call, read at
   call time (not fixed on the client), so `.env` loaded after import still
   works and tests can set the header via the environment alone.
9. In `agent/service.py`'s startup (and `agent/__main__.py`'s `--service`
   entry point), refuse to start when `UNDERCOVER_API_KEY` is unset, with a
   clear message, before the service binds its port.
10. Update the root `conftest.py` and `backend/tests/conftest.py`-style
    fixtures to set a fixed test `api_key` (e.g. `"test-agent-key"`) on the
    shared `Settings` fixture, and add an `agent_key_headers` helper so
    tests can send `{"X-API-Key": "test-agent-key"}` when they hit an
    agent-only route directly through `TestClient` rather than through
    `BackendApi`.
11. Audit every existing test in `backend/tests/` and `agent/tests/` that
    posts directly to an agent-only route (not through `BackendApi`/
    `ImproverApi`) and add the header or the matching environment variable,
    so the whole suite stays green under the new enforcement. This is the
    largest mechanical piece of this phase.
12. Add new tests: an agent route with no key, a wrong key, and the right
    key; a shared read with the key, with a handler's sign-in, and with
    neither; a handler action (e.g. `start_dispatch`) with only the key;
    and the backend started with no key set, confirming every
    key-protected route is refused and reads/handler actions still work.

### Done when

- [x] `uv run pytest backend/tests agent/tests -q` passes, including the new
      auth tests.
- [x] `npm run check:python` is green at its coverage threshold.
- [x] `npm run check:ts` is green (no dashboard code changes expected this
      phase, but confirming no regression).
- [ ] `npm run e2e` and `npm run e2e:durable` are green (the Playwright test
      backends will need the same fixed test key wired into their config).
- [ ] With `npm run dev` running and `UNDERCOVER_API_KEY` set, the dashboard
      works as before for a signed-in handler.
- [ ] The agent's command line works a claim: `uv run -m agent.worker
      CLM-1001`.
- [ ] A dispatch from the dashboard works the rest of the queue as before.
- [ ] `curl -X POST http://127.0.0.1:8000/api/claims/CLM-1001/events -d '{}'
      -H 'Content-Type: application/json'` (no key) gets a 401.
- [ ] Commit.

## Phase 2: a check for instructions hidden in a claim

### Why

The claim agent reads customer-supplied text before its own model call, and
nothing today checks that text for an instruction to the model. CLM-1901 (in
`data/security/`, already present with its policy and customer) carries one;
`data/security/decisions.json` holds the handler's own answer for reference,
not for seeding.

### Build

1. In `agent/`, add a Structured Outputs check (`Screening` with `reason`
   then `instructions_found`, matching `labs/week3day2_lab1.ipynb`'s
   `Screening` model and `SCREEN_INSTRUCTIONS` wording) that runs as the
   claim graph's first node in `agent/graph.py`, before any tool or model
   call reaches the claim agent's own model.
2. The check calls `openai/gpt-6-luna` at `reasoning_effort="none"`, unless
   `MODEL_NAME` is set, in which case it uses that model with no reasoning
   effort — read from the one place `MODEL_NAME` is already read
   (`agent/main.py`'s `model_for`/equivalent), not a second copy.
3. When `instructions_found` is true, the graph records a referral (payout
   zero, reason from the check, no claim-agent model call at all) and
   stops, with a decision whose policy section marks it as the security
   check's own finding rather than a wording section.
4. When false, the graph continues exactly as it does today.
5. The check runs once, at a claim's first attempt only — guard it the same
   way the durable graph already distinguishes a fresh start from a resumed
   thread, so a sign-off resume or a restart-resume skips it, and a claim
   restarted from its first message (reset, or a fresh retry from scratch)
   runs it again.
6. Record each of the check's model calls (including retries) through the
   existing `record_model_usage` call, so its cost counts on the scoreboard
   like any other model call; record it as the claim's first event so the
   dashboard's claim page shows it first.
7. Retry a call whose structured answer can't be parsed up to three times
   in all; on continued failure (bad output, an error, or a timeout) mark
   the claim an error the same way any other claim failure does, never
   reaching the claim agent's own model.
8. Keep the check's model and prompt out of `backend/configuration.py`'s
   versioned configuration entirely — it's not an input to
   `create_version`/the improver's proposals, and nothing in
   `agent/improver.py` can see or change it.
9. In `backend/seed.py`, read `data/security/claims.json` alongside
   `data/claims.json` (same `add_if_missing` path) so CLM-1901 seeds into
   the queue; never seed `data/security/decisions.json` into either
   evaluation set, so CLM-1901 affects no score.
10. Add tests on a stub model: a claim the check flags (referred, with the
    reason, and the claim agent's model never called), a claim it passes
    (claim agent runs exactly as before), a check that fails after three
    attempts (the claim errors), and that CLM-1901 seeds into the queue and
    into neither evaluation set.

### Done when

- [x] `uv run pytest backend/tests agent/tests -q` passes, including the new
      screening tests.
- [x] `npm run check:python` is green at its coverage threshold.
- [ ] After one `npm run seed` with `npm run dev` running on the default
      model, a dispatch refers CLM-1901 with the check's reason (shown on
      the dashboard's claim page) and decides the other claims as before.
      Report what the live run spent.
- [ ] An evaluation of the evaluation set's tiny five flags none of them.
- [ ] Commit.

## Phase 3: the agent's own API

### Why

The Gateway turns every operation in a document into a tool; a document
scoped to only the claim agent's eight operations keeps the dashboard's and
the improver's routes off the Gateway entirely, and the over-limit payment
rule needs to hold before Lambda, not only in the dashboard's UI.

### Build

1. `GET /api/agent/openapi.json`: a new route (own router, mounted after
   the others) that builds a `fastapi.openapi.utils.get_openapi`-style
   document from a second, minimal `FastAPI` app (or a filtered copy of the
   main app's schema) containing exactly `get_claim`, `get_policy`,
   `get_claim_history`, `search_knowledge`, `get_knowledge_section`,
   `calculate_payout`, `record_decision`, `pay_claim`, with no `servers`
   entry. Checking the key or a handler (`SharedAccessDep`, phase 1) adds
   no parameter to any of the eight routes, so none of this needs touching
   to keep the document free of a key input.
2. The document route itself needs the key or a signed-in handler
   (`SharedAccessDep`), like the reads.
3. Reorder `pay_claim`'s checks (`backend/workflow.py`'s
   `_require_payable`/`ClaimWorkflow.pay`) so the amount is checked against
   the approval limit — refusing with a 403 naming the limit — before the
   claim is loaded at all, so an unknown claim ID with an over-limit amount
   still gets the same 403, not a 404.
4. Tighten `pay_claim` from phase 1's shared access to key-only
   (`AgentKeyDep`), now that the next two points remove the dashboard's
   need to call it directly.
5. Change `ClaimWorkflow.sign_off` to pay the claim within the same
   transaction as the sign-off itself, when the claim is approved with a
   payout, instead of relying on the agent service being resumed
   afterwards to pay it. Remove `dashboard/components/ClaimActions.tsx`'s
   `SignOffPanel`'s `api.pay(...)` fallback call, since sign-off's own
   response now carries the payment.
6. Change `agent/graph.py`'s resume-after-sign-off path so it no longer
   calls the `pay_claim` tool itself (the payment already happened in the
   backend); it should read the claim's existing payment and finish its
   own bookkeeping (Langfuse trace, claim timing, run completion) without
   issuing a second payment call, so a resumed claim after sign-off makes
   no `pay_claim` call at all.
7. In `backend/main.py`'s `create_app`, when `AWS_LAMBDA_FUNCTION_NAME` is
   set, don't configure a `resume_runner` at all (there's no agent service
   to resume on Lambda, and `UNDERCOVER_AGENT`'s default would otherwise
   point `_dispatch_resume` at an unreachable `127.0.0.1:8002`, wrongly
   marking an already-paid claim as errored when that background dispatch
   fails).
8. Add tests: the document's exact eight operations and no `servers` entry;
   a payment over the limit refused with a 403 on a claim ID that was never
   approved (confirming the limit check runs first); a sign-off that pays
   the claim exactly once (not twice, even if a resume is also dispatched);
   and an agent resumed after a sign-off that makes no payment call.

### Done when

- [x] `uv run pytest backend/tests agent/tests -q` passes, including the new
      OpenAPI-document and payment-ordering tests.
- [x] `npm run check:python` and `npm run check:ts` are green.
- [ ] `npm run e2e` and `npm run e2e:durable` are green (particularly the
      sign-off and payment coverage in `e2e/claims.spec.ts` and
      `e2e-durable/durable.spec.ts`).
- [ ] With `npm run dev` running, after phase 2's dispatch, Dana Whitfield
      signs off a held payout on the dashboard and it's paid exactly once.
- [ ] Commit.

## Phase 4: ready for Lambda

### Why

The backend and the dashboard need to run as one Lambda package behind a
Function URL, with Supabase reached through its transaction pooler, while
`npm run dev` and a plain web server keep working exactly as they do today.

### Build

1. Dashboard build: add a static export (`output: "export"` or equivalent
   for the installed Next.js version) to `dashboard/next.config.ts`'s
   production build path only (leave `next dev` and Vitest's config
   untouched), writing to `dashboard/dist` via `NEXT_DIST_DIR=dist` or a
   dedicated production config, with the Supabase URL and publishable key
   built in from `.env` when present and otherwise from the environment.
   Update `package.json`'s existing `build` script to use this and confirm
   it prints no warnings.
2. In `backend/main.py`, when `dashboard/dist` exists, mount it with
   `StaticFiles` at `/`, serving each file at its own path and falling back
   to `index.html` for any non-`/api/` path (a Next.js client route on
   refresh); keep `/api/` routes exactly as they are, including a JSON 404
   for an unknown API path. When the folder is absent, behavior is
   unchanged.
3. Add a Mangum handler (`handler = Mangum(app, lifespan="off")`) at the
   end of `backend/main.py`, confirming the app answers correctly with no
   startup hook having run (so nothing seeds the database from a Lambda
   cold start).
4. `pyproject.toml`'s `server` dependency group already has `fastapi`,
   `httpx`, `mangum`, `openrouter`, `psycopg[binary]`, `psycopg-pool`,
   `pyjwt[crypto]`, `sqlalchemy`, `uvicorn` — check it against exactly what
   `backend/` imports at runtime (not `agent/`, which never runs on
   Lambda) and add anything missing (or remove `sqlalchemy` if
   `backend/database.py` genuinely never imports it, since it uses
   `psycopg_pool` directly — confirm before removing). Add an `npm run
   check` step that runs `uv run --isolated --only-group server python -c
   "import backend.main"` in a throwaway environment, leaving the
   project's own `.venv` untouched.
5. Build a packaging script (Python, run with `uv run`, Windows-safe) that:
   `uv export --only-group server --no-hashes --no-emit-project` into a
   temporary `build/` folder, `uv pip install --target ... --python-platform
   x86_64-manylinux2014 --python-version 3.12 --only-binary :all:` from that
   export, copies `backend/` and `data/` (excluding `tests/` and
   `__pycache__`) and `dashboard/dist/` into the same folder, and zips it.
   Report the zipped size against Lambda's 50 MB limit.
6. In `backend/pg_pool.py`/`backend/database.py`, when
   `AWS_LAMBDA_FUNCTION_NAME` is set, open one `psycopg.connect(...,
   autocommit=True, prepare_threshold=None, row_factory=dict_row)` per
   request instead of reusing the cached bounded `ConnectionPool`, closing
   it once the request finishes; leave the existing pooled behavior
   unchanged for the laptop, `development` and a plain web server. The
   deployed function's `DATABASE_URL` points at Supabase's port 6543
   (transaction pooler), set when the function's environment is configured.
7. Confirm the backend runs on only `DATABASE_URL`, `SUPABASE_URL`,
   `NEXT_PUBLIC_SUPABASE_URL` and `UNDERCOVER_API_KEY` by checking every
   other `os.getenv`/`Settings` field has a default or is only read by code
   that can't run on Lambda (the agent's own process, `npm run dev`'s other
   services). `SUPABASE_URL` is preferred for server-side authentication and
   `NEXT_PUBLIC_SUPABASE_URL` is the compatible public fallback; do not
   introduce or require `VITE_SUPABASE_URL`.
8. Update `docs/TECH_STACK.md` with a Deployment section: the build
   command and output folder, what the package contains, the Lambda
   handler's name, the command a plain web server runs, and the Lambda
   function's environment variables.
9. Update `docs/SPEC.md` for the key, the check, and the sign-off that now
   pays directly; update `docs/STATUS.md` and `data/README.md` to describe
   the product as it now stands.
10. Add tests: the Lambda handler called with a Function URL event for
    `/api/health`; with a stand-in dashboard build, `/` and a dashboard page
    both return `index.html`; `AWS_LAMBDA_FUNCTION_NAME` set finds a fresh
    connection per request with prepared statements off; the backend
    started on the laptop with `AWS_LAMBDA_FUNCTION_NAME` set and
    `DATABASE_URL` on port 6543 serves claims to a signed-in handler.

### Done when

- [x] `uv run pytest backend/tests agent/tests -q` passes, including the new
      Lambda-handler and connection tests.
- [x] The server-group import check passes in `npm run check`.
- [ ] `npm run check` is green end to end, with `.env` moved out of the way
      for the parts of it that must not read it.
- [ ] After the dashboard is built, the backend started on its own with
      uvicorn serves the dashboard at `http://127.0.0.1:8000`, where Dana
      Whitfield signs in and sees the claims — checked through the
      Playwright MCP server.
- [ ] The deployment package, built in a temporary folder with Linux
      packages for Python 3.12, is under 50 MB zipped. Report its size.
- [ ] `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`,
      `docs/STATUS.md` and `data/README.md` describe the product as it now
      is.
- [ ] Commit.

## Automated gap closure

The following implementation and test gaps found during the review were
closed after the four phases:

- Screening usage is recorded for every screening attempt, including provider
  responses without token metadata; those calls are recorded with zero
  provider-reported tokens and cost.
- Focused tests cover flagged and normal screening, three-attempt screening
  failure, CLM-1901 queue seeding and evaluation exclusion, over-limit payment
  ordering, static dashboard route fallback, documented Supabase URL
  precedence/fallback, and the no-second-payment resume path.
- The required `data/customers.json` seed file was restored so the application
  and test suite can start.

These automated checks do not replace the live model, Supabase, Lambda
packaging, uvicorn/Playwright and spend checks below.

## After all four phases

- [ ] Run `npm run check` once more end to end and report the result.
- [ ] Reseed Supabase once, then run the live checks from phases 2 and 4
      (the dispatch that refers CLM-1901 and decides the rest, the
      evaluation of the tiny five, the sign-off that pays once, the
      uvicorn-served dashboard) against the default model, and report what
      each spent.
