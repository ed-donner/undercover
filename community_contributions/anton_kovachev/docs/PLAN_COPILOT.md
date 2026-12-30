# Plan: the UnderCover Copilot

Source: `docs/COPILOT.md`, with the existing product and its constraints
described in `docs/SPEC.md`, `docs/TECH_STACK.md`,
`docs/CODE_STANDARDS.md`, `docs/PROCESS.md`, `docs/BRAND.md`,
`docs/STATUS.md`, and the related durable, security, context and Runtime
plans. Read the referenced course notebooks for implementation patterns, but
do not run them. No product code or AWS resources are changed by this plan.

## What we are building

A durable, handler-authenticated Copilot in a right-hand dashboard sidebar.
It uses a hand-written LangGraph state graph, the current handler's sign-in,
the existing app APIs and context layer, and a separate AgentCore Runtime
beside the claim agent. It can look up claims and business context, start
dispatches and evaluations, send held decisions back, and request a
human-confirmed sign-off. It records visible steps, preserves conversations
and confirmation waits in Supabase, and optionally recalls handler-specific
preferences and facts from S3.

The backend remains authoritative for identity, permissions, payment,
conversation ownership and persisted state. The Copilot never receives or
sends the claim agent's API key, never sees held-out handler answers, and
never treats model-generated content as a source of payment or success
figures.

## Implementation status

Phase 1 has started. Durable handler-owned conversations, turns, steps and
confirmation state are in the shared SQLite/PostgreSQL schema, with
handler-authenticated conversation routes. Copilot-safe customer search,
latest-dispatch, evaluation-measure, settings, over-limit compliance and
sign-off eligibility reads have also been added. Focused offline tests cover
these reads, handler isolation, evaluation-copy exclusion, answer-key
exclusion and empty results. OpenAPI contract and schema DDL tests have been
added, along with an opt-in PostgreSQL schema-reapplication test. The phase is
not complete until the full Python validation passes; live PostgreSQL
integration remains unverified without a disposable test URL.

## Starting point and design decisions

- **Use the product as it is, not a clean-slate design.** The backend uses
  PostgreSQL/Supabase in the `undercover` schema; LangGraph checkpoints use
  `PostgresSaver` with synchronous durable writes. The dashboard is Next.js
  App Router with Supabase sign-in and a typed API client. The claim agent
  already has a hand-written graph, an AgentCore app, a local service, a
  Gateway/context route, and S3/S3 Vectors/SageMaker customer memory.
- **Keep one source of truth for handler authority.** Resolve the handler
  from the bearer token through the app for every new message and every
  confirmation answer, before any model call. The exact bearer value is
  request-scoped graph context only (`context_schema`/`ToolRuntime`); never
  put it in graph state, LangGraph config, logs, steps, database rows,
  Runtime diagnostics or memory. Do not attach `UNDERCOVER_API_KEY` to a
  Copilot request. Existing API-key authentication takes precedence over
  other request credentials, so the Copilot must send only the handler
  bearer token.
- **Keep durable data in the app and the graph.** Persist conversation
  ownership, messages/turns, steps, status and confirmation data in the
  application database. Use the conversation ID as the graph thread ID and
  Runtime session ID; it must meet Runtime's 33-100 character,
  letters/digits/hyphens constraint. Runtime session reuse/recreation must
  not replace or lose the saved PostgreSQL graph state.
- **Use a manually assembled graph.** A model-call node, LangGraph `ToolNode`
  and loop; a separate node containing `interrupt()` for sign-off; resume
  with `Command(resume=...)`. Put the handler credential in graph context,
  not config. Do not use `create_agent`. Keep the overall Copilot path
  synchronous, with the AgentCore app registering each turn as an async task.
  Enforce the 25-model-call limit.
- **Use the existing context route and memory technology.** Context tools use
  `MultiServerMCPClient`: Gateway-only context tools when the Gateway is
  configured, or the direct context-layer MCP service otherwise. Handler
  memory is separate from customer memory, uses S3 objects and, for facts
  requiring semantic recall, a dedicated S3 Vectors index and SageMaker
  embeddings. Do not use AgentCore Memory.
- **Keep the model's authority narrow.** It may request an allowed operation,
  but tools and backend routes enforce handler permissions and claim state.
  The backend supplies all sign-off card fields, operational status and
  success-criterion figures. On referred claims, provide a read-only second
  opinion based on context-layer policy sources; do not record a new approve
  or decline decision through the Copilot unless an explicitly authorized
  handler action and API contract is identified during implementation.
- **No unsupported operations.** For settings, configuration, improvement
  rounds or other unavailable actions, the Copilot explains that it cannot do
  them and points to the dashboard location.
- **Treat notebooks as patterns, not authority.** Read
  `labs/week2day2.ipynb`, `labs/week2day3.ipynb`,
  `labs/week3day2_lab2.ipynb`, `labs/week3day3.ipynb`,
  `labs/week3day4_lab1.ipynb`, `labs/week3day4_lab2.ipynb`, and
  `labs/week3day5_lab1.ipynb` without executing them. Match the Copilot
  runtime name `copilot` and deploy it alongside `agent`; where notebook
  content differs from `docs/COPILOT.md`, this brief wins, particularly for
  S3-based handler memory instead of AgentCore Memory.
- **Do not assume live integration is verified.** `docs/TECH_STACK.md` and
  `docs/STATUS.md` say AgentCore/Gateway/S3/S3 Vectors live behavior remains
  unverified and the Runtime build is not release-ready. The status currently
  records an offline policy-test failure associated with the already-modified
  local `runtime/policy.json`. Recheck the baseline before implementation;
  preserve that local change and do not weaken the test or overwrite the
  policy to force a green result.
- **No AWS changes during implementation or planning.** Runtime synthesis,
  staged-package checks and stubbed transport tests are offline. Live
  invocation or deployment is a separately authorized final activity and
  must not create, change or delete resources without the student's request.

## Phase 1: API, identity and durable data contracts

Establish the persistence and authenticated API foundation before adding the
Copilot UI or model loop. This phase also identifies exactly which existing
reads and actions can be reused and adds only the missing API capabilities.

Todo:

1. Re-read the current auth, database, claim, dispatch, evaluation, settings
   and dashboard API implementations before choosing routes. Keep all
   application tables in the existing `undercover` schema and add explicit
   PostgreSQL migrations; do not introduce SQLite as a runtime database.
2. Define typed records for a handler-owned conversation, its turns,
   chronological steps and pending confirmation. A conversation needs its
   handler owner, first-question title, created/updated timestamps and a
   Runtime-compatible ID. A turn needs its user message, assistant answer,
   model-call/cost/time summary, start/end timestamps and one of
   `working`, `waiting_for_confirmation`, `done`, `failed` or `stopped`.
3. Persist step input/output summaries and state (`working`, `done`,
   `refused` or `failed`) with timing. Store only data safe for the handler
   UI; never store the bearer token, API key, raw authorization headers or
   secrets in steps.
4. Persist confirmation state with a server-generated confirmation ID,
   claim ID and operation type, authoritative claim/customer/payout/reason
   snapshot, requesting handler, creation time and resolution state. Keep
   confirmation resolution idempotent and tied to its owning conversation
   and handler.
5. Add handler-authenticated routes to create/list/get conversations, start
   a turn, list its steps and answer a pending confirmation. Every route has
   a required typed request, `operation_id`, one-line docstring and no
   optional inputs, per `docs/TECH_STACK.md`. Enforce conversation ownership
   in every read and write, not only in the dashboard.
6. Add the missing authorized reads: customer lookup by name or ID with
   policies/history/queue claims; latest dispatch summary; evaluation
   measures without exposing handler answer keys or reasons to the Copilot;
   settings needed for concurrency/objectives/approval limit; and one
   code-computed compliance read returning counts of queue claims paid above
   the approval limit and of those with handler sign-off.
7. Check whether an existing authorized read reports whether the current
   handler can sign off a particular held claim. Add a narrow read or extend
   an existing handler-authorized read if needed. Do not use a model-supplied
   handler ID or permission assertion.
8. Add customer-name search and any required latest-dispatch/evaluation/
   compliance query with parameterized SQL and explicit authorization.
   Ensure evaluation copies and answer keys remain inaccessible to ordinary
   Copilot tools.
9. Add backend repository/service/route tests for owner isolation, 401/403,
   unknown conversation/claim IDs, duplicate confirmation answers, concurrent
   message rejection, missing data and empty result sets. Add migration tests
   for both new and pre-existing PostgreSQL schemas.
10. Update `docs/SPEC.md` with the three success criteria and their
    operational meaning. Update `docs/CODE_STANDARDS.md` with the Copilot
    component and its identity/data-boundary rules.

Success criteria:

- [ ] An authorized handler can create and list only their own conversations;
      a different handler cannot read, continue or answer one.
- [ ] Migration from the current database schema creates conversation, turn,
      step and confirmation storage in `undercover`, and re-running it is
      safe.
- [ ] API tests show every Copilot route requires a signed-in handler and
      satisfies the operation ID, docstring and required-input contract.
- [ ] A request with an invalid/expired sign-in is rejected before any agent
      operation; no request containing the agent API key can be mistaken for
      an ordinary Copilot handler request.
- [ ] Customer name/ID search returns only authorized customer records,
      policies and claims; latest dispatch/evaluation reads return summaries
      and measures but never labeled-set answer keys or handler reasons.
- [ ] The over-limit compliance read returns both counts in one response and
      returns zero/zero when no over-limit payments exist.
- [ ] Tests show a pending confirmation is returned from persisted state after
      a database/app restart and cannot be answered by another handler.

## Phase 2: Copilot graph, authenticated tools and visible step events

Build the model/tool loop and read/action tool layer. Every turn begins with
server-side identity validation and then routes requests through capabilities
the signed-in handler actually has.

Todo:

1. Add a Copilot package module beside the claim agent, keeping the claim
   graph, dispatcher and improver behavior unchanged. Add
   `backend/instructions/copilot.md` with the Copilot's purpose, permitted
   reads/actions, success criteria, citation expectations, plain business
   English and US-dollar response style. Instructions should describe goals,
   not prescribe a rigid tool sequence.
2. Define typed Copilot state and tools for the claim queue/detail/activity,
   policy, customer, latest dispatch, evaluation measures, settings,
   compliance counts, and the context layer's seven existing lookups. Add
   dispatch, evaluation, send-back and sign-off-request tools only for the
   permitted operations.
3. Implement a hand-written `StateGraph`: model-call node, `ToolNode`, and
   conditional loop. Default to OpenRouter
   `deepseek/deepseek-v4.1-flash` with medium reasoning effort; use
   `MODEL_NAME` when configured and defer to that provider's reasoning
   default. Set the 25-model-call cap and record each model call, token/cost
   data available from the provider, and elapsed turn time.
4. Validate the incoming handler sign-in against the app before the graph's
   first model call and again for every message or confirmation answer. Pass
   the accepted credential to each app tool via ephemeral `context_schema`
   and `ToolRuntime`; do not put it in saved graph state or config.
5. Build a Copilot-specific app client over the existing connection patterns.
   Attach the handler bearer token only to requests to the app; never attach
   `X-API-Key`. Do not log request headers, request bodies containing
   credentials or raw model/provider errors.
6. Record each tool step with the app as it starts and finishes. Include
   sanitized input, bounded output, elapsed time and context-layer file,
   system, owner and review date where present. Represent refusals and
   failures distinctly from successful results; never give the model a
   success-shaped fallback for a refused operation.
7. Add context lookup routing matching the claim agent: with
   `UNDERCOVER_GATEWAY_URL`, expose only the seven `undercover-context`
   Gateway tools to the Copilot; without it, use the direct context layer.
   Reuse the existing MCP names and source attribution. Do not expose
   `undercover-app` Gateway tools to this graph.
8. Add least-privilege tool wrappers. Dispatch/evaluation default concurrency
   comes from settings unless the handler specifies a positive bounded value;
   return the backend's conflict/refusal reason unchanged in safe form.
   A handler without sign-off permission receives a clear explanation
   without an attempted sign-off action.
9. For a referred claim, load the claim and supporting policy/context records
   and return a second, source-attributed statement that it appears to support
   approval or decline. Keep it advisory; do not change the claim's decision.
10. Add stub-model tests for each read and action, valid/invalid identity,
    direct/Gateway context routes, refusal handling, context attribution,
    tool-loop limits, no answer-key access and no API-key transmission.

Success criteria:

- [x] Stub-model tests prove the graph uses a model node, LangGraph `ToolNode`
      and loop, makes no more than 25 model calls, and never uses
      `create_agent`.
- [x] Invalid handler credentials fail before the stub model is invoked.
      Valid credentials reach app tools but never appear in the graph
      checkpoint, graph config, steps, logs or memory.
- [x] Tests assert app requests carry the handler bearer token and do not carry
      `UNDERCOVER_API_KEY`; API-key-authenticated requests are never emitted
      by Copilot code.
- [x] Gateway and direct context stand-ins expose the same seven lookups;
      the Gateway path includes only `undercover-context` tools and retains
      file/system/owner/review-date attribution.
- [x] Tool steps are visible in persisted order, show in-progress and terminal
      state, and distinguish refused/failed calls from successful results.
- [x] A referred-claim question returns a context-grounded advisory second
      opinion without writing an approve/decline decision.
- [x] Starting a dispatch/evaluation uses settings defaults when omitted,
      honors valid handler overrides, and passes backend conflicts to the
      handler without inventing success.
- [x] With `MODEL_NAME` unset, the Copilot graph selects OpenRouter
      `deepseek/deepseek-v4.1-flash` at medium reasoning effort. Setting
      `MODEL_NAME` selects that model instead without changing the configured
      default.

## Phase 3: Durable turns, confirmations, waits and success criteria

Make multi-step conversations safe across restarts, Runtime sessions and
concurrent requests. Implement the critical sign-off and evaluation flows
before adding optional memory.

Todo:

1. Compile the Copilot graph with the existing PostgreSQL `PostgresSaver`,
   using the conversation ID as the thread ID and synchronous checkpoint
   durability. Keep app conversation/turn state and graph checkpoint state
   consistent enough to recover each transition after process failure.
2. Add a separate sign-off node that checks handler permission and reads the
   held claim, customer, exact payout and agent reason from the backend. The
   model may identify the intended claim, but may not provide or alter card
   fields. Persist the confirmation and call LangGraph `interrupt()`.
3. On Sign off and pay, validate handler identity, confirmation ownership,
   current permission and current claim state again. Resume with
   `Command(resume=...)`; let the backend's atomic sign-off operation record
   the payment exactly once. Make the backend transaction the final authority
   and make repeated submissions idempotent. On Cancel, resume with a cancel
   value, make no payment call and answer that no sign-off occurred.
4. Ensure the interrupt node is replay-safe because LangGraph reruns an
   interrupted node from its beginning. Checkpoint before pausing; on resume
   do not repeat earlier reads, dispatches, evaluations, send-backs or
   payments. The pending card survives reload and a new Runtime session.
5. Enforce one active turn per conversation with a database-level conditional
   update/lock. Refuse a second message with a conflict while a turn is
   `working`; allow exactly one answer while a turn is
   `waiting_for_confirmation`.
6. Implement durable turn completion, error and stale recovery. A failed
   turn shows a short safe error. A turn still marked working 20 minutes
   after start, or 20 minutes after confirmation answer, becomes `stopped`
   and the handler may continue with a new message. A turn awaiting
   confirmation is not working and is never marked stopped. Do not claim that
   marking stale work stopped cancels a provider-side operation.
7. For dispatch/evaluation wait requests, start or identify the work once,
   then poll that specific authorized work ID in application code every few
   seconds for at most 15 minutes. Do not call the model repeatedly to check
   progress. On timeout, report that work is still running and where it can be
   followed in the dashboard. While waiting, let the dashboard refresh the
   queue as usual.
8. After dispatch completion, compute the claims needing handler attention
   from backend records: held payouts, referrals/handler work, and unworked
   sent-back claims. Keep this filtering and all counts in code.
9. Add a code-backed success-criteria read/response flow. Start evaluation of
   the whole held-out set using configured agent concurrency; wait on that
   evaluation ID. For a completed evaluation, obtain straight-through share
   and accuracy from its persisted measures and accuracy objective from
   settings. Obtain over-limit paid/signed-off counts from the single backend
   compliance read. The model may explain the values, but cannot calculate or
   invent them.
10. If the whole-set evaluation is refused, fails, stops or exceeds 15 minutes,
    omit both evaluation figures and their meet/not-met conclusions, explain
    why, and still report the over-limit compliance criterion. When no such
    payment exists, report it as met and state that there are no over-limit
    payments yet.
11. Add tests for graph interruption/restart/replay, payment exactly once,
    cancel, permission denial, duplicate confirmation, stale turns, work
    polling timeout/refusal/completion, and success-criteria cases including
    failed evaluation and zero over-limit payments.

Success criteria:

- [x] Confirmation card data is derived only from app records; unauthorized
      handlers never see a sign-off card and the backend still rejects an
      unauthorized final action.
- [x] A confirmed over-limit sign-off pays exactly once. Cancel pays nothing.
      Reloading or creating a fresh Runtime session restores the same pending
      confirmation and continues from its saved graph state.
- [x] Tests prove work completed before the interrupt is not repeated after
      confirmation and that the graph's interrupt node is safe when replayed.
- [x] Concurrent messages for one conversation result in one accepted turn;
      separate handler-owned conversations can proceed independently.
- [x] Working turns become stopped at the 20-minute rule; a waiting
      confirmation does not. A handler can send a new message after failed or
      stopped work.
- [x] Dispatch/evaluation waiting polls only the returned work ID, does not
      re-call the model for polling, stops at 15 minutes, and accurately
      distinguishes done, refused, failed, stopped and still-running work.
- [x] The 3 success criteria are present in `docs/SPEC.md`. Tests verify the
      whole-set evaluation (not tiny set), exact stored figures, objective,
      zero-payment case, failed/partial/timed-out evaluation behavior and
      accurate aggregate conclusion.

## Phase 4: Separate handler memory

Add opt-in memory after authorization and durable turns are sound. Keep it
physically/logically separate from the claim agent's customer memory.

Todo:

1. Add typed handler-memory configuration for a dedicated S3 object prefix,
   dedicated S3 Vectors index and SageMaker embedding endpoint. When every
   required setting is absent, memory is off; partial configuration is an
   explicit error, not a silent fallback. Never use AgentCore Memory.
2. Namespace each object/index request using the handler ID resolved from
   the signed-in session. Do not accept handler ID, actor, namespace or
   ownership from model output or user message.
3. At the start of each turn, load preferences directly by handler ID and
   retrieve only relevant facts through the handler-specific vector index.
   Emit a normal persisted step containing a sanitized summary of what was
   found. Never return another handler's memory.
4. After the turn completes, extract only relevant preferences/facts from
   the handler's user message and the final Copilot answer. Never extract
   tool calls/results, checkpoint contents, confirmation credentials or
   bearer/API keys. Keep extraction in application code or the configured
   model; embeddings only index text and do not extract memory.
5. Use stable IDs and safe read/modify/write semantics for preference updates.
   Prevent concurrent updates from silently overwriting one another (for
   example, versioned conditional writes). Do not make a turn appear failed
   solely because an optional memory write failed; log a sanitized warning
   and retain a retryable/observable result if the implementation supports
   retry.
6. Add tests with stub S3, vector and embedding clients for memory off,
   incomplete settings, retrieval, isolation, concurrent preference update,
   extraction allowlist and failed read/write. Verify the claim agent's
   customer-memory bucket, prefixes, index and data are not used.
7. Add least-privilege Copilot Runtime IAM grants for only the handler-memory
   object prefix, handler index and configured embedding endpoint. Preserve
   the existing agent role's scopes and do not grant access to customer
   memory through the Copilot role.

Success criteria:

- [ ] With memory settings absent, Copilot works and exposes no memory tools;
      with partial settings it fails explicitly before silently using another
      storage system.
- [ ] Memory is namespaced from the authenticated handler ID; tests prove two
      handlers cannot retrieve or overwrite each other's preferences/facts.
- [ ] Every turn performs a relevant memory lookup and persists a visible
      sanitized lookup step; after completion it saves only allowed message
      and answer-derived preferences/facts.
- [ ] Tokens, tool calls/results, tool output and customer memory are never
      written to handler memory.
- [ ] Concurrent preference updates detect conflicts instead of silently
      losing an update; an unavailable optional memory service does not erase
      or alter a completed claim/payment action.
- [ ] Offline IAM tests show access only to the Copilot handler-memory
      resources and configured embedding endpoint, not the claim agent's
      customer-memory resources.

## Phase 5: Dashboard sidebar and operator experience

Integrate the Copilot on every signed-in route without making existing pages
or end-to-end flows unusable.

Status: The Phase 5 dashboard implementation is in place. `npm run check:ts`
passes, including formatting, ESLint, TypeScript and dashboard Vitest
coverage. Cypress component tests and offline Playwright checks pass, including
the standard navigation flows with the sidebar open and an explicit light/dark
Copilot surface check. Backend tests verify exactly-once payment, and a
Playwright stand-in verifies the regular claim page refreshes after a confirmed
Copilot turn. Live payment-to-dashboard integration and automated accessibility
checks remain follow-ups.
The UI displays an explicit unavailable state if a turn remains waiting but
the backend no longer returns an authorized pending confirmation; resolving
that orphaned wait requires a backend contract change.

Todo:

1. [x] Add a shared sidebar to the signed-in dashboard shell. It opens by default
   on first sign-in, collapses to its own icon/tab, remembers the choice in
   that browser, occupies layout space on wide screens and overlays the page
   on narrow screens.
2. [x] Renew Supabase sign-in before sending a message or confirmation answer
   whenever less than 20 minutes remain. Send the current bearer with each
   call and do not place it in Copilot component state, conversation state,
   step data or browser-persisted conversation metadata. Show the verified
   handler's name from the app.
3. [x] Add conversation controls: New conversation, newest-first conversation
   history titled from each first question, first-name greeting and clickable
   suggested questions for an empty conversation. Restore the selected
   conversation and pending confirmation after page refresh.
4. [x] Render handler messages right-aligned and Copilot markdown responses
   left-aligned. Sanitize/render markdown safely; link claim IDs to the
   existing claim page. Show the full answer only when the turn completes and
   a compact model-call/cost/time summary below it.
5. [x] Render one compact card per step with the correct category icon, tool name
   and main input; show working spinner/elapsed seconds and done duration,
   refusal or failure reason. Expand cards to bounded asked/returned detail
   and context file/owner. Give mutating actions a distinct visual treatment
   and animate new cards subtly.
6. [x] Poll steps/status once per second only while the selected conversation has
   a working turn; stop polling when idle or when the component unmounts.
   Show a working indicator between cards. Do not stream answer text.
7. [x] Render the confirmation card from persisted backend-provided fields, with
   Sign off and pay and Cancel. Disable message entry while a confirmation is
   waiting and require one of those answers first. Reflect authorized,
   unauthorized, stale and already-resolved confirmation errors explicitly.
8. [x] Keep the queue/claim/dashboard refresh behavior responsive while the
   sidebar is open. Follow `docs/BRAND.md` fonts, colors, light/dark mode,
   plain US English, readable focus states and accessible labels.
9. [x] Add unit and Cypress component tests for conversation history, markdown,
   links, tool-card state/details, polling start/stop, open/collapse
   persistence, confirmation data/actions, message composer Enter/Shift+Enter
   behavior. Light/dark browser coverage is verified; automated accessibility
   checks remain a follow-up.
10. [x] Add Playwright tests with the existing e2e stand-ins for every signed-in
    page, including viewport coverage and the existing navigation flows with
    the sidebar open. The dedicated tests cover all signed-in routes,
    narrow-screen overlay/collapse persistence, confirmation cancellation and
    light/dark Copilot surfaces with offline stand-ins. No browser test may
    call a real model, Supabase Auth, AWS, Gateway or external database.

Success criteria:

- [x] Playwright shows the Copilot on every signed-in dashboard page, open on
      first sign-in; the collapsed choice survives reload in that browser.
- [x] On narrow viewports it overlays the page; on wide viewports the page
      remains usable beside it. Existing end-to-end flows pass with the
      sidebar open.
- [x] Conversation titles/order, empty greeting/suggestions, restored turns,
      messages, markdown, claim links, expanded step details and model usage
      summary render from persisted records.
- [x] An active conversation polls at about one-second intervals; an idle
      conversation causes no polling. Leaving the page stops the poll.
- [x] The confirmation card shows backend-provided values only; Cancel records
      no payment; Sign off and pay records one payment and updates the regular
      claim UI. Backend exact-once tests and offline browser stand-ins cover
      those paths; live service integration is not verified.
- [x] Supabase session is renewed before either action if under 20 minutes
      remain; failed renewal prevents sending. The signed-in handler name is
      correct.
- [x] Cypress, dashboard unit tests and Playwright browser checks pass in light
      and dark mode without live service access. Automated accessibility
      checks remain a follow-up.

## Phase 6: AgentCore packaging, operational docs and final verification

Package the Copilot alongside the claim agent without disturbing platform
configuration, then complete offline checks. Run any live checks only after
offline completion, a reseed and explicit authorization for the existing
deployed resources.

The Week 3 Day 5 deployment notebook was read without executing its cells.
It conflicts with the Copilot brief by describing AgentCore Memory and sharing
the claim-agent API-key credential with both runtimes. This implementation
follows `docs/COPILOT.md`: isolated S3/S3 Vectors/SageMaker handler memory and
only `OPENROUTER_API_KEY` plus `DATABASE_URL` fetched by the Copilot Runtime.

Status: Offline implementation and verification are complete. `npm run check`
with `.env` unavailable passes through Python, TypeScript, server, context,
packaging and synthesis checks, then stops at the preserved user-modified
static policy. Standard, durable, static, Cypress and Copilot-specific browser
checks pass. No deployment or live handover was authorized; Copilot changes
are committed separately from unrelated worktree changes.

Todo:

1. [x] Read the relevant notebook source cells without executing them, compare
   the named Copilot runtime and resource settings to this brief, and record
   any conflict. Keep the deployment names from the brief: runtime `copilot`,
   deployed beside `agent`, one `agentcore deploy`, platform version V2.
2. [x] Add the Copilot as the second runtime in `agentcore/agentcore.json` and
   only the required start/build wiring in `runtime/`. Preserve the platform
   team's other project files. Use the same package and `runtime` dependency
   group as the claim agent; add the Copilot's own entrypoint file.
3. [x] Make the Copilot AgentCore app use `BedrockAgentCoreApp`, a single
   operation-dispatching entrypoint, no import-time setup, first-request
   initialization, and `{"operation":"health"}` returning
   `{"healthy":true}`. Register each turn as an async task and keep the graph
   synchronous. On Runtime listen on port 8080; locally bind only to
   `127.0.0.1:8081` without an app API key.
4. [x] On first Runtime request, fetch only `OPENROUTER_API_KEY` and
   `DATABASE_URL` from AgentCore Identity. Forward `UNDERCOVER_API`,
   `UNDERCOVER_GATEWAY_URL` and complete S3-memory settings from
   `agentcore/.env.local` as deployment-time non-secret settings. The
   Copilot must not fetch or use the agent API key credential.
5. [x] Configure the app's local transport with `UNDERCOVER_COPILOT`, default
   `http://127.0.0.1:8081`, and Runtime transport with
   `UNDERCOVER_COPILOT_RUNTIME`. Use each conversation ID as the Runtime
   session ID; support a new Runtime session resuming the same persisted
   graph state. Retry only the documented session-start/stop conflict that
   proves the invocation did not reach the app; never blindly replay an
   invocation with uncertain delivery.
6. [x] Grant the Copilot Runtime role only Gateway invocation and the handler
   memory objects/index/embedding endpoint it needs. Keep context calls on
   the Gateway in Runtime even though the direct MCP route is available
   locally. Do not add AgentCore Memory or broaden the claim agent's role.
7. [x] Add offline tests for local bind/health, operation payload validation,
   lazy credential initialization, local/Runtime transport selection,
   session ID validation, safe conflict retry, staged package contents and
   synthesized IAM resource/action scope. Verify health through the exact
   file Runtime starts with only the `runtime` dependency group installed.
8. [x] Update `docs/TECH_STACK.md` Deployment with the second runtime, settings,
   Identity credentials, local address, Runtime address, package and least
   privilege. Update `docs/PROCESS.md` only where needed for the Copilot's
   testing/deployment steps, and keep `docs/STATUS.md` accurate about what is
   offline-tested versus live-unverified.
9. [x] Run focused Python and TypeScript tests while implementing, then
   `npm run check` with `.env` moved out of the way, without relaxing
   thresholds or disabling checks. Run the existing standard, durable and
   static Playwright/Cypress checks, Runtime package check and Lambda/server
   checks as applicable. Preserve and report any independently verified
   baseline failure.
10. [ ] Run the end-to-end handover last, only after one reseed, using a bounded
    run and the default model. In one conversation signed in as Dana:
    dispatch with 10 agents and report handler work; explain one held claim;
    send it back with a note; choose another held payout and confirm payment;
    run the whole-set success criteria evaluation. Check every figure against
    persisted Scoreboard/claim/compliance records. Restart local services and
    reopen the conversation to confirm persistence; test a handler without
    sign-off permission, and check light/dark themes with Playwright.
11. [x] Use the deployment notebook only for its intended authorized deployment
    work. Live Gateway, Runtime, Supabase and S3 memory checks require the
    student's explicit authorization and existing resources; this plan does
    not provision, alter or tear down AWS resources. Record actual model/API
    spend and any unavailable live check; do not claim a live result from an
    offline test.
12. [x] Commit at the end of each implementation phase as `docs/PROCESS.md`
    requires. Do not push. Update `docs/STATUS.md` at each implementation
    phase; finish by reporting checks, live-check status and any remaining
    integration limitation.

Success criteria:

- [ ] The project has a second AgentCore runtime named `copilot`, alongside
      `agent`, deployed by the same project command and using platform V2;
      unrelated platform-team configuration is preserved. The configuration
      is validated offline; deployment itself was not authorized or run.
- [x] Local health responds on `127.0.0.1:8081`; packaged Runtime health
      responds through the actual Copilot entrypoint with only the `runtime`
      dependency group installed.
- [x] Copilot initializes lazily, fetches only the two allowed Identity
      credentials, and does not log tokens or perform setup at import.
- [x] Local direct context and Runtime Gateway-only context routes are
      covered by stand-ins; Runtime IAM synthesis is limited to the Gateway
      and handler memory resources.
- [x] New Runtime sessions resume the same durable conversation; an
      explicitly safe session conflict is retried, but uncertain delivery is
      never replayed.
- [x] Updated `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`,
      `docs/PROCESS.md`, `docs/SPEC.md` and `docs/STATUS.md` agree with the
      implementation and document live validation boundaries.
- [x] `npm run check` passes offline with `.env` unavailable and no lowered
      coverage or disabled rule. All added package, Runtime and dashboard
      browser tests pass, or any baseline failure is reproduced and reported
      without changing unrelated files. The command reaches Runtime checks and
      stops only at the existing static-policy assertion for the user-modified
      `runtime/policy.json`; staged-package and synthesized-policy checks pass.
- [ ] After a single reseed, the five-step Dana handover succeeds on the
      deployed dashboard when separately authorized; the three criterion
      figures are checked against app records, the conversation survives a
      restart, and reported spend/limitations are factual.
      Not run: live deployment and services require explicit authorization.

## Out of scope

- Streaming answer text, mid-turn stop/cancel, conversation sharing,
  renaming or deletion.
- Changing settings, agent configuration or improvement rounds through the
  Copilot.
- Reading customer memory from the Copilot, or allowing handler memory to
  affect claim decisions.
- AgentCore Memory, real payments outside the existing atomic sign-off
  record, or any payment based on model-authored card data.
- Creating, deleting, deploying or otherwise changing AWS resources without
  explicit authorization.

## Optional Langfuse tracing enhancement

- [x] Add optional metadata-only Langfuse tracing for model calls, tools,
      confirmation, memory and turn lifecycle, with a stable trace ID across
      confirmation resume.
- [x] Ensure missing credentials and Langfuse initialization, event or flush
      failures cannot interrupt Copilot work.
- [x] Test disabled tracing, safe event payloads, stable resume IDs and
      telemetry failure handling without contacting Langfuse.
- [x] Document the configuration, privacy boundary and validation in
      `README.md`, `docs/COPILOT.md`, `docs/CODE_STANDARDS.md`,
      `docs/TECH_STACK.md`, `docs/PROCESS.md` and `docs/STATUS.md`.

## Diagnostic logging enhancement

- [x] Generate a fresh opaque `X-Request-ID` for each dashboard Copilot API
      request. Derive a stable opaque trace ID per conversation turn, propagate
      it as `X-Copilot-Trace-ID` through worker app calls, and reuse it for a
      confirmation resume without logging conversation, turn, claim or handler
      identifiers.
- [x] Emit structured JSON lifecycle events for turn acceptance, dispatch
      success/failure/uncertain delivery, background operation start/finish,
      identity validation, model call start/completion/failure, app API
      outcomes, confirmation waits/resumes and turn completion/failure.
- [x] Restrict operational log fields to validated correlation IDs, static
      route/endpoint groups, operation or model names, status, duration,
      exception class, provider HTTP status and allowlisted provider request
      ID. Classify JWT rejection as `expired`, `invalid_signature`,
      `invalid_audience`, `invalid_issuer`, `malformed` or `invalid_token`.
- [x] Keep request/response bodies, authorization headers, tokens, prompts,
      answers, tool arguments/results, customer/claim content and raw provider
      or backend error text out of both operational logs and Langfuse.
      Langfuse remains optional; missing credentials or telemetry errors do
      not interrupt turns, and confirmation resumes join the original trace.
- [x] Add focused tests for request/trace ID format and propagation, stable
      trace reuse on resume, safe JWT categorization, model/provider and app
      request failures, structured event fields and absence of private data.

Success criteria:

- [x] A dashboard request ID is visible only as an opaque correlation value;
      the same turn trace ID links backend dispatch, worker, app-request and
      model events, including a confirmation resume.
- [x] Invalid identity is logged with a safe category and status before any
      model call; provider failure logs contain only allowlisted status,
      request ID and exception class, never raw exception text.
- [x] Tests prove request/trace IDs are format-validated and no token,
      authorization value, prompt, answer, tool/customer/claim data or raw
      error body is emitted.
- [x] Langfuse can be disabled or unavailable without failing a turn; when
      enabled, its safe operational events use the same trace across resume.
