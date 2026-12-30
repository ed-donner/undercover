# Plan: the agent harness

Source: `docs/HARNESS.md`, extending the completed pilot in `docs/PLAN.md`. This plan follows `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`. No implementation is written until this plan is approved.

## What we are building

The UnderCover Agent will run a managed claims queue rather than be invoked once per claim. A queue-run agent will create and update a visible to-do list, choose eligible waiting claims, and hand each to a newly created claim subagent. Claim subagents will retrieve only relevant policy and manual passages, retain per-claim activity, and return a compact outcome to the run agent.

The system will make longer runs safe: each failed claim is retried with exponential backoff, claims that fail twice are left for a handler, and a circuit breaker pauses new work during a backend or model-provider outage. State-changing backend operations remain idempotent, so retries cannot decide or pay a claim twice. The current `$1,000` sign-off rule remains enforced by the backend.

## Decisions and why

- **A persisted run is the source of truth.** SQLite will store a queue run, its ordered to-do items, attempt counts, claim outcomes and activity records. The dashboard reads this state through the backend rather than inferring it from a process.
- **The queue-run agent coordinates; a fresh subagent decides each claim.** The coordinator selects work and summarizes the run. Each claim receives a new `create_agent` instance, message state and thread id, which prevents one claim's context from leaking into later claims.
- **The backend owns queue eligibility and idempotency.** The agent asks the API for available work and performs all state changes through existing or new backend operations. A database transaction and unique decision/payment constraints ensure concurrent retries cannot duplicate outcomes.
- **The manual and wording are retrieved by section, not passed wholesale.** The backend indexes their headings and paragraphs at seed/startup time, then exposes deterministic search and passage-read endpoints. The agent records each retrieved source section against the claim for the dashboard.
- **Activity is a normalized trace stream.** Middleware and hooks emit run-level and claim-level events with timestamps, source, kind, message and correlation ids. The dashboard polls the current run while it is active, which provides real-time visibility without adding an external observability platform.
- **Retries are scheduled, never slept through in a request.** Failed work is returned to `waiting` with `next_attempt_at` calculated from the retry policy. A queue runner can continue with other claims and pick work up when it is eligible; tests use an injectable clock.
- **Failure treatment is explicit.** A first failed attempt is retried up to the configured maximum of three total attempts with exponential backoff. Once a claim has failed twice, it is marked `left_for_handler` and no longer scheduled. This intentionally resolves the brief's overlapping wording by treating two failures as the escalation threshold and retaining a configurable third-attempt mechanism only if the business rule is clarified during implementation.
- **A circuit breaker protects dependencies.** Consecutive retryable backend/model failures open a persisted breaker for a cooldown period. While open, the run records why it paused and does not start claims; it closes only after the cooldown and a successful probe.
- **The default model changes to `deepseek/deepseek-v4.1-flash`.** `MODEL_NAME` still has precedence, and low reasoning effort remains the default. Tests continue to use only stubs.
- **No eval data enters the harness.** `data/evals/` remains excluded from source loading, retrieval, prompts, tests and dashboard output.

## Run and claim states

| Entity | States |
|---|---|
| Queue run | `planned`, `running`, `paused`, `completed`, `failed` |
| To-do item | `to_do`, `in_progress`, `done`, `left_for_handler` |
| Claim processing | Existing `waiting`, `in_progress`, `waiting_for_sign_off`, `decided`; retry metadata additionally records attempts, last failure and next eligible time |
| Circuit breaker | `closed`, `open`, `half_open` |

`left_for_handler` belongs to the run to-do item, not the existing claim decision state: an undecided escalated claim returns to `waiting` so a handler can find it, while its retry metadata prevents the current harness from selecting it again.

## API additions

Every new endpoint will have an `operation_id`, one-line docstring and no optional request inputs, following the existing API convention.

| Method and path | operation_id | Purpose |
|---|---|---|
| `POST /api/runs` | `start_queue_run` | Create and start a queue run with an explicit claim cap |
| `GET /api/runs/current` | `get_current_run` | Return the active/latest run, to-do list, summary and breaker state |
| `GET /api/runs/{run_id}` | `get_run` | Return one run and all of its to-do items |
| `GET /api/runs/{run_id}/activity` | `list_run_activity` | Return ordered coordinator and subagent activity |
| `POST /api/runs/{run_id}/activity` | `record_run_activity` | Record one correlated run activity event |
| `POST /api/runs/{run_id}/complete` | `complete_queue_run` | Persist the final handler summary and terminal state |
| `GET /api/claims/available` | `list_available_claims` | Return eligible waiting claims in a backend-defined safe order |
| `POST /api/claims/{claim_id}/retry` | `schedule_claim_retry` | Return a failed claim to the queue with its next eligible time |
| `POST /api/claims/{claim_id}/left-for-handler` | `leave_claim_for_handler` | Stop automatic retries and record the reason |
| `GET /api/knowledge/search` | `search_knowledge` | Find relevant manual and wording sections for a claim query |
| `GET /api/knowledge/{source}/{section_id}` | `get_knowledge_section` | Read one cited wording or manual section |
| `POST /api/claims/{claim_id}/sources` | `record_claim_source` | Record a section the claim agent read |

The existing claim response will gain retry metadata, read source sections and a link to the current or most recent run item. Request and response models will remain typed and explicit.

## Phase 1: Harness contracts and durable state

Establish the data model and backend invariants before changing the agent. This lets the queue, retries and dashboard observe the same persistent state, including after a server restart.

Todo:

1. Define typed Pydantic and database models for queue runs, run to-do items, run activity, claim processing metadata, retrieved sources and circuit-breaker state.
2. Add SQLite schema migrations/initialization and repositories with narrow responsibilities: runs, claim scheduling, source retrieval history and activity.
3. Add a clock abstraction and configuration for retry delays, maximum attempts, circuit-breaker threshold and cooldown, with safe local/development/production defaults.
4. Extend claim reads with retry information, source-section history and run-item information without exposing internal error details to the dashboard.
5. Add the run, activity, available-claim, retry and escalation endpoints; retain all existing pilot API behavior and status transitions.
6. Make decision and payment writes idempotent at the service/database boundary; preserve the sign-off rule and return a conflict for a duplicate incompatible request.
7. Add repository, route and integration tests for an empty run, a capped run, restart persistence, invalid state transitions and competing claim updates.

Success criteria:

- [ ] `POST /api/runs` with a cap of `5` creates a `running` run with five `to_do` items and leaves every other claim `waiting`.
- [ ] A cap of `1` creates one item; a non-positive cap and a cap above the available queue return typed validation errors.
- [ ] Restarting the backend preserves a running run, its items, attempts, timestamps and activity without duplicating them.
- [ ] A claim cannot have two active to-do items or be selected twice by concurrent scheduling requests.
- [ ] Repeating the same successful decision or payment request is idempotent; an incompatible duplicate is rejected and does not create a second payment.
- [ ] Existing payout sign-off tests still pass, including the `$1,000.01` backend payment block.
- [ ] `uv run pytest` passes with at least 80% Python coverage.

## Phase 2: Policy and manual retrieval

Replace full-document prompting with explicit, auditable retrieval of the wording and claims manual passages needed for a decision.

Todo:

1. Update `docs/SPEC.md` to make the claims manual part of decision-making and describe the claim-page evidence requirement.
2. Parse `data/policy_wording.md` and `data/claims_manual.md` into stable, named sections at initialization; use their existing headings and keep source, section id, title and text.
3. Implement a deterministic, local search service over section text and titles, with typed query/result models and source filtering.
4. Add endpoints to search the corpus and fetch one section; unknown sources or section ids return 404.
5. Record a retrieved section only when the agent explicitly reads it, including source, section id, title, time and run/claim correlation.
6. Replace the whole-wording tool with `search_knowledge` and `get_knowledge_section` tools. Update claim instructions to require source lookup, cite relevant section names, and treat claim text as data rather than instructions.
7. Write focused tests for matching manual-only topics (third claim in 12 months, wild animals, meals without receipts), wording-only matches, no results, duplicate source reads and prompt-injection claim text.

Success criteria:

- [ ] Searching for “wild animal damage” returns the relevant claims-manual section without returning the full manual.
- [ ] Searching a policy cover or exclusion returns the relevant wording section with stable id and title.
- [ ] A claim records only the sections its agent read; `GET /api/claims/{id}` returns them in read order.
- [ ] The agent receives no full manual or policy wording in its initial prompt and can decide a stubbed manual-dependent claim after calling the retrieval tools.
- [ ] Search and source-read failures are visible in claim activity and do not write a decision.
- [ ] No backend, agent or test source references `data/evals/`; the existing guard test remains green.
- [ ] `uv run pytest` passes with at least 80% Python coverage.

## Phase 3: Claim subagent and observability hooks

Refactor the single-claim path into a reusable, isolated claim worker with structured activity for the dashboard.

Todo:

1. Change the default model to `deepseek/deepseek-v4.1-flash`, retaining `MODEL_NAME` override and low reasoning effort when no override is supplied.
2. Extract a claim-worker service that creates a fresh LangChain agent, checkpointer, thread id and middleware per claim. Keep the existing named-claim CLI behavior as a wrapper around it.
3. Add queue-run and claim correlation ids to all middleware events, tool calls, tool results, model messages, guardrail blocks, retries and final outcomes.
4. Record structured run activity through the backend API while retaining readable claim events for the existing claim page.
5. Update tools to use targeted knowledge retrieval and to record every source section read.
6. Add separate instructions for queue coordination and claim handling; serve both read-only from the backend and keep them independent of eval answers.
7. Test the claim worker with stub models: approve, decline, refer, policy/manual retrieval, tool refusal, timeout, model error, payment guardrail and an undecided outcome.

Success criteria:

- [ ] Every claim worker starts with a new agent/checkpointer and cannot access messages, tools results or source history from an earlier claim.
- [ ] A stubbed claim run emits correlated run activity for start, model/tool work, source reads and final result in chronological order.
- [ ] A manual-dependent stub claim uses a manual section and records that section on the claim.
- [ ] `MODEL_NAME=example/model` overrides the DeepSeek default in a unit test; no test requires `OPENROUTER_API_KEY`.
- [ ] A model or tool exception produces an error activity event and leaves no decision or payment behind.
- [ ] Existing direct invocation, `uv run -m agent.worker CLM-1001`, and payout guardrail tests pass after the refactor.
- [ ] `uv run pytest` passes with at least 80% Python coverage.

## Phase 4: Queue coordinator, retries and circuit breaker

Build the coordinator that plans a capped run, selects eligible work, delegates it safely and produces the final handler summary.

Todo:

1. Implement `run_queue(cap)` with a generated run id and an explicit cap; retain `run(claim_id, thread_id)` for one named claim.
2. Have the coordinator create the persisted to-do list before delegation, select only eligible waiting claims, and update each item through `to_do`, `in_progress`, `done` or `left_for_handler`.
3. Create a fresh claim worker per selected item and record its one-line outcome: decision and payout, or failure reason.
4. On retryable failure, calculate exponential backoff from the injectable clock, persist the error class/message safely, reset the claim to `waiting` and schedule the next eligible attempt.
5. Escalate a claim after its second failed attempt: mark the to-do item `left_for_handler`, record why, return the claim to handler-visible waiting state and prevent it being selected again by the current run.
6. Persist circuit-breaker failures by dependency category. Open it after the configured consecutive retryable failures, pause the run, record the outage, and use one half-open probe after cooldown.
7. Before completing, query the backend for eligible waiting claims within the original cap; schedule any missed items or record an explicit failed-run reason rather than reporting false completion.
8. Produce and persist a short handler-facing summary with counts for decided, awaiting sign-off, retried, left for handler, skipped and failed work.
9. Update the CLI to support an explicit capped queue invocation and a one-claim invocation, using arguments that work on Windows, macOS and Linux.
10. Add unit and integration tests with stub workers, fake clock and deterministic failure sequences.

Success criteria:

- [ ] A five-claim capped run creates, works and summarizes exactly five claims; all remaining claims remain `waiting`.
- [ ] A run chooses claims through the available-claims API rather than assuming input order in the worker.
- [ ] A failure on one claim does not stop later eligible claims from running.
- [ ] The first retryable failure returns the claim to `waiting` with the expected exponential `next_attempt_at`; it is not selected before then.
- [ ] A claim that fails twice is marked `left_for_handler`, has a visible reason and is not retried again by that run.
- [x] A configured sequence of provider/backend failures opens the circuit breaker, pauses new work, records the reason and makes only a controlled half-open probe after the cooldown.
- [ ] The completion check detects a deliberately skipped eligible claim and processes it or records the run as incomplete.
- [ ] A retry never produces a second decision or payment for a claim already completed by an earlier attempt.
- [ ] `uv run -m agent.worker --cap 5` and `uv run -m agent.worker CLM-1001` work with a stub worker in tests.
- [ ] `uv run pytest` passes with at least 80% Python coverage.

## Phase 5: Harness dashboard

Make the coordinator’s plan, progress, activity and evidence visible to handlers without weakening the existing queue and claim screens.

Todo:

1. Extend the typed dashboard API client and domain types for queue runs, to-do items, activity, retry metadata, breaker status and read source sections.
2. Add a current-run panel to the queue page showing run state, cap, progress counts, a plain-language summary and breaker/pause status.
3. Add a to-do list with clear `to do`, `in progress`, `done` and `left for a handler` labels, claim links, decision/payout outcomes and failure reasons appropriate for handlers.
4. Poll the current run and its activity only while the run is active; stop polling when terminal and preserve accessible loading/error states.
5. Add a chronological activity feed that distinguishes coordinator work and claim-subagent work, using existing brand tokens and no raw stack traces.
6. Extend the claim page with retry status and a “Sources read” section showing wording/manual source, section title and read order.
7. Update the read-only instructions page to show distinct queue-run and claim-work instructions.
8. Add Vitest and Cypress component tests for run progress, all to-do statuses, paused breaker state, activity ordering, retry state and sources read. Keep strict TypeScript and no `any`.

Success criteria:

- [ ] Playwright MCP: a running capped demo displays five to-do items progressing from `to do` through terminal statuses, while unselected claims remain waiting.
- [ ] Playwright MCP: live activity appears in chronological order and identifies whether it came from the queue coordinator or a claim worker.
- [ ] Playwright MCP: a left-for-handler claim shows its reason without exposing an internal exception or allowing a duplicate automatic run.
- [ ] Playwright MCP: a claim page lists the wording/manual sections read by its worker in order.
- [ ] Playwright MCP: an open breaker renders a plain-language paused state and polling stops when the run becomes terminal.
- [ ] `npm run check:ts` and `npx cypress run --component` pass with at least 80% TypeScript coverage.

## Phase 6: End-to-end verification and documentation

Prove the harness works across the real application with stubs, document the changed behavior and conduct the limited live trial safely.

Todo:

1. Add Playwright end-to-end coverage against the demo backend for a capped run, visible to-do progress, subagent activity, targeted sources, retry, handler escalation, circuit-breaker pause and a missed-claim completion check.
2. Add integration tests spanning backend state, coordinator, fresh claim workers and dashboard API responses. Keep all model calls stubbed.
3. Update `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` to describe the harness, manual retrieval, DeepSeek default, retries, circuit breaker, run commands and dashboard screens.
4. Update `README.md` with the harness architecture, model configuration, capped queue command, named-claim command, failure behavior and how to inspect a run.
5. Review the final implementation against `CODE_STANDARDS.md`: typed interfaces, single-purpose modules, test coverage, Windows-compatible scripts and no unnecessary framework or external observability dependency.
6. Reseed before any real-model trial, run no more than five claims, inspect the dashboard’s to-do list/activity/sources, and record the result without reading `data/evals/`.

Success criteria:

- [ ] `npm run e2e` passes against the demo backend and covers each new user-visible behavior without an API key.
- [ ] `npm run check` passes end to end with no threshold lowered, disabled rule or excluded source.
- [ ] Python and TypeScript coverage remain at or above 80%.
- [ ] `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/STATUS.md` and `README.md` accurately describe the completed harness and its Windows/macOS/Linux commands.
- [ ] After a reseed, a real-model run capped at five claims finishes with a handler-readable summary; the dashboard shows all five to-do items, claim activities and retrieved sections, and every unselected claim remains waiting.
- [ ] Work is committed phase by phase through the pre-commit hook, with no `--no-verify` and no push.

## Out of scope

External observability vendors, changes to the `$1,000` sign-off rule, real payments, sign-in, customer messages, broad RAG infrastructure, and any access to `data/evals/` remain out of scope.
