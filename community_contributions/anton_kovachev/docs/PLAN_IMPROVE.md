# Plan: agent improvement, configuration and sign-in

Source: `docs/IMPROVE.md`, `labs/week2day5.ipynb`, `docs/SPEC.md`,
`docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and
`docs/BRAND.md`. No implementation starts until this plan is approved.

## What we are building

Handlers will sign in to a production-ready dashboard where they can manage
versioned claim-agent configurations, inspect judged evaluation results, and
run a durable improvement round. The improver will read evaluation evidence,
propose changes, wait for handler approval, evaluate approved versions, keep or
roll back them by the business rule, and propose the next recipe.

The existing claim queue, durable claim graph, dispatch controls, evaluation
sets and scoreboard remain usable. A dispatch and an evaluation will record the
configuration version they used. The claim agent will continue to receive only
its own backend tools and configuration; it will not receive scores or handler
decisions.

### Required lab alignment

The implementation follows the four-part structure in
`labs/week2day5.ipynb`:

1. A judge with a reference answer.
2. Version 1 and its scores.
3. One round of improvement.
4. Improving the improver.

The lab's implementation style is the guide for the judge, version records,
recipe, improver tools and human approval flow. Where the lab and this brief
differ, this brief wins. In particular, the product uses durable PostgreSQL
state, authenticated handlers, the existing service and dashboard, and the
explicit spending and rollback rules below.

## Decisions and boundaries

- **Backend owns configuration and improvement state.** Versions, recipes,
  settings, rounds, proposals, approvals, verdicts and costs are persisted in
  the `undercover` schema.
- **The claim agent and improver have separate clients.** The claim-agent API
  client cannot fetch evaluation scores, handler decisions, settings or
  proposals. The improver client owns those operations.
- **Version snapshots are immutable.** A dispatch or evaluation stores the
  selected version and reasoning effort at creation time, so later edits do not
  change historical results.
- **One active stretch of work.** Only one dispatch, standalone evaluation or
  improver work stretch runs at a time. A round waiting for handler approval
  releases the work lock and can be resumed after a restart.
- **The backend remains authoritative.** It enforces allowed models, spending
  limits, approval permissions, round transitions and the keep-or-rollback
  rule. Nothing proposed by the improver takes effect before approval.
- **Tests use stand-ins.** Unit and integration tests never call a model,
  OpenRouter, Jev or Supabase Auth. End-to-end tests use local Auth and judge
  stand-ins.
- **The appearance setting is browser-local.** Light, dark or system choice is
  remembered by the browser and is not a backend setting.

## Data and API shape

The exact models and paths may follow existing naming conventions, but the
implementation will provide these capabilities:

| Area | Required backend capability |
| --- | --- |
| Auth | Validate Supabase access tokens, resolve the signed-in handler by email, and require a handler for every dashboard page and handler action. |
| Configuration | List versions, return the current version, create approved versions, show instruction diffs, and expose the version used by a run or evaluation. |
| Recipes | Store immutable recipe versions, diffs and approval state; expose the current recipe and recipe history. |
| Settings | Read settings for every signed-in handler; permit approval-limit, objectives, noise, tolerance, round budget and evaluation concurrency changes only to handlers allowed to sign off over the limit. |
| Judge | Grade explanations from F to A with score 0–3, same-grounds and same-section probabilities, mismatch data and separate judge cost. |
| Rounds | Start/stop one round, expose progress and history, submit proposal approval/rejection, record verdicts, costs and the settings snapshot. |
| Improver | Start/resume durable work, execute `read_results`, `propose_change`, `run_evaluation` and `propose_recipe`, and resume human approvals after restart. |

Every new operation must have an `operation_id`, one-line docstring, explicit
typed inputs and no optional API inputs, matching the repository contract.

## Phase 1: Handler sign-in and authorization

Make the dashboard and backend authenticated before adding new pages or
actions. The handler identity must come from the signed-in Supabase session,
not from a handler picker or a request body.

Todo:

1. Add the handler email to the backend model, seed it from
   `data/handlers.json`, and set `can_approve_over_limit` to `false` for
   Marcus Oyelaran and Priya Raman.
2. Add typed backend authentication using PyJWT and Supabase's public JWKS
   endpoint, with audience `authenticated`; resolve the token email to a
   seeded handler and return clear 401/403 errors.
3. Add a dashboard Supabase client using
   `NEXT_PUBLIC_SUPABASE_URL` and
   `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, with sign-in, session restore and
   sign-out.
4. Send the access token with every dashboard API request and protect every
   page, including the existing queue, claim, scoreboard and instructions
   pages.
5. Replace handler selection for sign-off and rejection with the signed-in
   handler. Add authorization checks for dispatch, evaluation, round,
   proposal, setting and sign-off actions.
6. Add local Auth stand-ins and backend token fixtures for unit, integration
   and Playwright tests. Keep agent-service writes unauthenticated until the
   later API-key build.
7. Add signed-in handler identity and sign-out controls to the shared header.

Success criteria:

- [ ] `uv run pytest backend/tests agent/tests` passes with auth fixtures and
  coverage remains at least 80%.
- [ ] A request with no token, an invalid token and a token for an unknown
  email are refused; a valid token resolves to the correct handler.
- [ ] Dana can sign off an over-limit payout; Marcus and Priya receive 403 and
  no sign-off is recorded.
- [ ] Marcus and Priya cannot start or stop a round, approve or reject a
  proposal, or change settings; the API explains the permission reason.
- [ ] Dashboard requests include the session token, unauthenticated pages
  redirect to sign-in, and sign-out removes access.
- [ ] Playwright signs in through the Auth stand-in, shows the handler name in
  the header, and can sign out and sign back in.

## Phase 2: Versioned configuration, recipes and settings

Persist the claim-agent configuration and improver recipe as controlled,
immutable versions, then expose the settings that govern improvement.

Todo:

1. Add a configuration version model and tables containing instructions,
   model, reasoning effort, change summary, proposer, approver and timestamps.
   Seed version 1 from `backend/instructions.md`,
   `openai/gpt-6-luna` and low reasoning effort.
2. Add a recipe version model and seed the lab's first recipe in a file beside
   the instructions. Store recipe diffs and approval metadata.
3. Add model-allowlist data in `data/`, including reasoning efforts and input
   and output prices. If `MODEL_NAME` selects a free model, expose it as the
   only allowed model with default reasoning and zero price.
4. Add persisted settings for approval limit, objectives, noise, tolerance,
   round budget and improver evaluation concurrency, seeded from the lab
   values and concurrency 25. Record every change with handler and timestamp.
5. Implement Python `difflib` output for instruction and recipe changes.
6. Ensure dispatches and evaluations snapshot and display the current
   configuration version; a round snapshots its settings and recipe at start.
7. Add backend routes and typed dashboard API methods for configuration,
   recipes and settings. Keep the existing instructions route compatible or
   redirect it to the current configuration.
8. Add the Configuration and Settings pages, including version history,
   held-out scores, diffs, model pricing and permission explanations.
9. Add the appearance selector for light, dark and system themes using a
   browser-persisted preference.

Success criteria:

- [ ] After `npm run seed`, configuration version 1 and recipe version 1 are
  present and exactly match the seeded instruction and recipe files.
- [ ] A dispatch and an evaluation each return the configuration version and
  model settings they used; changing the current version does not rewrite
  historical records.
- [ ] A permitted handler can change each editable setting and the audit
  record names the handler and timestamp; other handlers receive 403.
- [ ] A new approval limit applies to decisions recorded after the change,
  while existing decisions retain their recorded outcome.
- [ ] Configuration and recipe diffs show additions and removals from the
  immediately preceding version.
- [ ] The Configuration page shows the current version, all versions, scores
  and diffs; the Settings page shows editable values, model prices and
  disabled controls with reasons.
- [ ] Dashboard unit tests cover version rendering, diff rendering, settings
  permissions and all three theme choices.

## Phase 3: Explanation judge and scored evaluations

Add the Jev judge as a backend-only module and extend evaluation data so
explanations can be compared without exposing held-out handler reasons to the
improver.

Todo:

1. Extend evaluation answer keys with handler reason and policy reference,
   including the held-out set, while keeping them out of claim-agent reads.
2. Implement a dedicated `typesafe/jev-1.13` client using OpenRouter's
   Decisions endpoint, `server_url` from the environment, a ten-second
   timeout and retries disabled.
3. Grade each decided evaluation claim in parallel. A missing agent decision
   receives F without a judge call; a judge failure is not graded and is
   excluded from averages.
4. Store score 0–3, the most-probable letter F–A, same-grounds and
   same-section probabilities, mismatch classification and judge cost.
5. Add average grade and grade coverage to evaluation metrics and the
   scoreboard. Show claim-level handler and agent comparisons, grade and both
   checks on an evaluation detail page.
6. Add version-aware evaluation creation and score queries for whole-set and
   held-out runs. Ensure the improver can see only held-out aggregate scores,
   never held-out claim reasons or answer keys.
7. Add a test judge and focused tests for probabilities, letter selection,
   missing decisions, ungraded claims, cost, timeout and parallel completion.

Success criteria:

- [ ] Stub-judge tests grade an explanation from F through A without rounding
  the score to select the letter.
- [ ] Same-grounds and same-section values are persisted as probabilities and
  render as yes/no alongside the numeric evidence.
- [ ] A missing decision is F and does not call the judge; a judge failure is
  not graded and does not affect the average.
- [ ] Evaluation completion records claim-agent cost and judge cost
  separately, and the scoreboard displays average grade beside existing
  measures.
- [ ] An evaluation detail page shows every claim's handler decision/reason,
  agent decision/reason, grade and two checks without leaking held-out
  explanations to improver APIs.
- [ ] `uv run pytest backend/tests agent/tests` passes, including isolation
  tests proving the claim-agent API still cannot reach scores or handler
  decisions.

## Phase 4: Durable improver and improvement-round lifecycle

Implement the lab's improver as a sixth agent with durable checkpoints,
bounded spending, human approval and keep-or-rollback decisions.

Todo:

1. Add `agent/improver.py` using `create_agent` with GPT-6 Luna at medium
   reasoning effort, `parallel_tool_calls=False`, the current recipe and
   explicit goals. Honor `MODEL_NAME` and the allowed-model settings.
2. Add an improver backend client of its own with the lab tool names:
   `read_results`, `propose_change`, `run_evaluation` and `propose_recipe`.
3. Implement `read_results` with current version scores, latest evaluation
   misses, five weakest correct explanations, handler and agent evidence,
   judge data, prior rounds, business settings, remaining budget and allowed
   models. Held-out input contains scores only.
4. Implement proposal persistence, instruction/model/reasoning diffs and
   model-allowlist validation. Invalid proposals return to the improver and
   never reach a handler.
5. Add `HumanInTheLoopMiddleware` to both proposal tools with a dedicated
   PostgreSQL `PostgresSaver`, synchronous durability and a unique thread per
   round.
6. Add round records for recipe version, settings snapshot, current and
   tried versions, reasons, before/after scores, approvals, rejections,
   verdict, costs and timestamps.
7. Implement the round state machine: initial evaluations when required,
   improver work, change approval/rejection, one evaluation-set run and two
   held-out runs after approval, verdict, recipe proposal approval/rejection,
   and finished/stopped states.
8. Enforce the keep rule: held-out objectives must be met, at least one
   measure must improve beyond noise, none may worsen beyond tolerance, and a
   missing grade or stopped/unaffordable evaluation rolls back.
9. Add spending estimation and enforcement across improver calls, all round
   evaluations and judge calls. Refuse work that exceeds remaining budget;
   stop new claims once the limit is spent.
10. Integrate with the existing one-run service lock. A round waiting for
    approval releases the lock; stopping prevents new calls and evaluations;
    restart resumes from the durable checkpoint and preserves its settings.
11. Add Langfuse session/tracing metadata for the round and its evaluations.
12. Add backend routes for start, stop, current round, proposal approval or
    rejection and round detail, all with handler authorization.

Success criteria:

- [ ] Stub-agent tests cover a kept version, a rolled-back version, no grade,
  stopped evaluations, budget exhaustion, cost/time fractions and all
  accuracy/grade noise and tolerance comparisons.
- [ ] A proposal changes nothing before approval; rejection reason reaches the
  improver; invalid models return to the improver; approval while a dispatch
  runs is refused without recording a proposal decision.
- [ ] A round uses the settings and recipe captured at start even if global
  settings change later.
- [ ] The round runs missing initial evaluations, then performs one evaluation
  set run and two held-out runs for an approved version, with held-out
  aggregates only in the improver context.
- [ ] A kept version becomes current; a rollback leaves the current version
  unchanged and records why. A round stopped before its verdict leaves the
  current version unchanged; stopping after its verdict preserves the verdict.
- [ ] A round waiting for approval survives an agent-service restart and
  resumes from its Postgres checkpoint with no duplicate proposal or model
  call.
- [ ] Budget enforcement refuses an unaffordable evaluation and marks a
  cut-short evaluation stopped; no new claim starts after the limit is spent.
- [ ] Backend, agent and integration tests pass with no external model,
  judge, Auth or Langfuse calls.

## Phase 5: Improvement, Configuration and Settings dashboard

Build the handler-facing pages and bring existing pages to the same
enterprise-software standard without changing their behavior.

Todo:

1. Add shared page headers, breadcrumbs/navigation state, spacing, table
   alignment, status labels, units and consistent loading, empty and error
   states.
2. Build the Improvement page with current round state, progress steps,
   proposal diff, before/after model settings, approval/rejection dialog,
   stop control, round history, held-out accuracy/grade chart and version
   and recipe diffs.
3. Add confirmation dialogs before starting/stopping rounds, approving or
   rejecting proposals and changing settings. Keep dialogs keyboard-accessible
   and clear about irreversible or costly actions.
4. Update Configuration page details and Settings page controls for
   permissions, model list, objectives, tolerances, budget and concurrency.
5. Add navigation entries for Claims, Scoreboard, Configuration, Improvement
   and Settings; preserve existing claim and scoreboard behavior.
6. Add loading overlays and stable layout placeholders so polling never causes
   page jumping.
7. Apply `docs/BRAND.md` in light and dark modes: Instrument fonts, color
   states, readable diff colors, right-aligned numeric columns and laptop
   layout.
8. Add Vitest and Cypress component tests for all new views, dialogs, status
   states, permissions and theme behavior.

Success criteria:

- [ ] The Improvement page renders loading, empty, error, waiting-for-approval,
  working, verdict and stopped states with actionable next steps.
- [ ] The proposal dialog shows instruction additions/removals and model and
  reasoning changes; approval and rejection require the expected confirmation
  and reason.
- [ ] Round progress shows initial evaluations, improver work, approval,
  final evaluations, verdict and recipe approval accurately.
- [ ] Configuration shows version scores and diffs; Settings shows permitted
  and disabled controls with reasons; the theme persists per browser.
- [ ] Existing queue, claim and scoreboard flows still pass their focused
  tests and retain their prior API behavior.
- [ ] `npm run check:ts` and `npx cypress run --component` pass with at least
  80% TypeScript coverage.
- [ ] Playwright checks every new page at laptop width in light and dark
  modes, with no visible layout jump during refresh.

## Phase 6: End-to-end validation, documentation and handover

Verify the complete workflow with stand-ins, then perform the bounded real
model checks described in the brief.

Todo:

1. Extend the Playwright harness with Auth and judge stand-ins and configure
   all addresses through environment variables. Tests must not read `.env`.
2. Add end-to-end flows for sign-in, sign-out, permission differences,
   configuration versions, settings changes, a proposal rejection followed by
   approval, round progress, version keep/rollback, theme switching and
   existing queue/claim/scoreboard behavior.
3. Add integration coverage for backend, improver service, Postgres
   checkpoints, evaluation dispatcher, judge and round state transitions.
4. Run `npm run seed`, start the local services, and manually validate with
   Playwright as Dana: two rounds, first rejection, subsequent approvals,
   current version update, version diffs and Langfuse session lookup.
5. Validate as Marcus: an over-limit payout cannot be signed off, and settings
   and round actions explain why; validate as Dana that the same actions work.
6. Start a dispatch at concurrency 25 on the current version and confirm the
   recorded version, sign-off identity and durable claim behavior.
7. Record live spend and keep real-model validation to the brief's bounded
   runs; report held-out run differences beside noise and tolerance.
8. Update `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`,
   `docs/STATUS.md`, `data/README.md` and `README.md` for sign-in, versions,
   judge, improver, settings, configuration, commands and environments.
9. Run the complete check and fix failures without lowering thresholds,
   disabling rules or using `--no-verify`.

Success criteria:

- [ ] The Auth stand-in Playwright suite passes with no Supabase, OpenRouter,
  Jev or external model calls.
- [ ] `npm run check` passes with Python and TypeScript coverage at or above
  80%, all integration tests and all Playwright tests green.
- [ ] After one seed, the complete signed-in Dana and Marcus flows work as
  specified, including proposal approval/rejection, settings permissions and
  payout sign-off.
- [ ] A restart while a round waits for approval resumes from PostgreSQL
  checkpoints without duplicate work.
- [ ] The Configuration page records the version used by dispatches and
  evaluations, and the Improvement page records round cost, verdict and
  held-out before/after scores.
- [ ] Screenshots of every page in light and dark mode pass the product-design
  review against `docs/BRAND.md`; identified issues are fixed.
- [ ] Live validation spend is reported and remains within the brief's
  expected budget.
- [ ] Documentation describes local, development, production and Windows
  setup, and `npm run seed` restores version 1, recipe 1 and empty rounds.

## Out of scope

Do not add customer messaging, real payments, handler sign-up, changes to
business objectives or allowed models through the UI, access for the claim
agent to scores or handler decisions, or any unrelated Week 3 security/API
key work.
