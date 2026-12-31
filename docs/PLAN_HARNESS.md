# Agent harness plan

Build the agent harness in six phases. Keep backend persistence as the source of truth for claim state and run plans, then add queue orchestration, focused claim workers, retrieval and recovery. This order lets each layer be checked with stub models before the dashboard and live trial depend on it.

## Phase 1: Run and to-do state

Add backend-backed state for an agent run and its to-do items. A run records its status and the claims it plans to work; each item has a claim, status (to do, in progress, done or left for a handler), and a concise description. Expose operations for creating a run, reading its current plan and updating item status. Keep this state in the existing backend persistence layer so the dashboard can read the same state as the agent.

- [x] `uv run pytest -q` passes with tests for creating and reading a run, preserving item order and status, and updating an item through its supported statuses.
- [x] Backend operation tests verify every new operation has an `operation_id`, a one-line docstring and no optional inputs.
- [x] API tests verify a run plan is returned in a stable shape, and that queue and claim responses do not expose `data/evals/` content.

## Phase 2: Queue dispatcher, cap and command line

Change the agent entry point so a run can select waiting claims, plan them in an order chosen by the dispatcher, and work the resulting list. Support a maximum claim count for trials and a named-claim mode. Keep the run summary short and report each claim's decision and payout or failure. Before completing a run, compare its planned work with the waiting claims eligible under the cap and pick up any it missed.

- [x] Stub-model tests verify a queue run selects no more than its cap, leaves unselected claims waiting, and includes all selected claims in its persisted plan.
- [x] CLI tests verify `uv run -m agent`, `uv run -m agent --limit 5`, and `uv run -m agent CLM-1001` invoke queue, capped and named-claim modes respectively; update the exact cap syntax in `docs/STATUS.md` to match implementation.
- [x] Stub-model tests verify the dispatcher chooses claim order, returns a concise per-claim summary, and checks for waiting claims omitted from its plan before finishing.
- [x] A test with a dispatcher that initially omits an eligible waiting claim verifies the missed-claim check adds it without exceeding the cap.

## Phase 3: Fresh per-claim worker

Have the dispatcher give each planned claim to a newly initialized claim worker with a clean conversation state. Reuse the existing backend tools and record every progress step against that claim. Return one concise line with the decision and payout, or the failure and next handling state. Do not let worker context carry over between claims.

- [x] Stub-model tests verify each planned claim gets a separate worker invocation and conversation state, and that one worker's context is not present in the next claim's prompt.
- [x] Agent tests verify each worker gets only its claim's backend-provided context and records progress and its final decision through backend operations.
- [x] Agent tests verify claim workers cannot call payment operations and an approval above $1,000 remains waiting for handler sign-off.
- [x] `uv run pytest -q` passes for queue and single-claim paths without making model calls.

## Phase 4: Relevant policy and manual lookup

Add retrieval tools that let a claim worker search and read relevant sections of the policy wording and `data/claims_manual.md`, rather than receiving either whole document. Record each section read in claim activity so handlers can inspect the evidence used. Update the instructions to decide from those sources only and keep held-out evaluations out of prompts, tools and retrieval indexes.

- [x] Stub-model tests verify workers search and read selected sections from both the policy wording and claims manual, and do not receive either full document as initial context.
- [x] Backend and agent tests verify the sections read are recorded on the claim and returned by the claim detail API.
- [x] Prompt and retrieval tests verify neither claims manual instructions nor decision content is sourced from `data/evals/`; repository search of the agent and backend finds no read path into that directory.
- [x] Update `docs/SPEC.md` to remove the pilot's “Not for now” manual exclusion and state that decisions follow the manual as well as policy wording.

## Phase 5: Recovery and dashboard visibility

Make failures local to a claim so the queue run continues. A failure before decision returns the claim to waiting for retry; after two failed attempts, mark its run item left for a handler. Prevent duplicate decisions or payments. Show the active run's to-do list on the queue page, and show the policy/manual sections read on the claim page. Update the instructions page to display separate queue and claim instructions as read-only text.

- [x] Stub-model tests verify a provider error or failed step does not stop later claims, resets an undecided claim to waiting for retry, and retries it on the next eligible attempt.
- [x] Stub-model tests verify a claim that fails twice is left for a handler, decided claims are never decided twice, and no retry can pay a claim twice.
- [x] Dashboard tests verify current run items and each supported status render on the queue page, and the claim page lists sections read from both sources; queue, run and selected claim refresh while a run is active.
- [x] Dashboard tests verify queue and claim instructions are visible and read-only; `npm run check:ts` passes.
- [x] `npm run e2e` passes for the handler journey with a stubbed run plan and inspected sections; queue recovery and continuation pass in stub-model agent tests.

## Phase 6: Defaults, documentation and full checks

Set `deepseek/deepseek-v4.1-flash` with low reasoning effort as the default while preserving `MODEL_NAME` overrides. Update the product documents and operating instructions. Run the complete check suite, then perform the requested five-claim trial after reseeding with the default model and confirm the remaining claims are waiting.

- [x] Configuration tests verify the DeepSeek default and low reasoning effort, and verify `MODEL_NAME` overrides the default.
- [x] Update `docs/TECH_STACK.md` to describe the new default and queue/claim agent structure, and update `docs/STATUS.md` with queue, cap and named-claim commands, run summaries, to-do visibility, retries and retrieval behavior.
- [x] `npm run check` exits successfully, including Python lint, format, type and unit checks, TypeScript lint, format, type and unit checks, and Playwright.
- [x] After reseeding, run the agent with the default model capped at five claims; verify the run summary covers five claims, five planned items finish with evidence recorded, and the other 20 claims remain waiting.
