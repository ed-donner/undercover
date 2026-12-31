# Pilot plan

Build the claims pilot in six phases. The backend is the source of truth for claims and payment controls; the agent uses only backend operations; the dashboard presents the queue and claim activity to handlers.

## Phase 1: Claims data and backend operations

Load the operational seed data from `data/` into SQLite without importing or exposing `data/evals/`. Add typed persistence and API operations for listing the queue, reading a claim with its policy, customer history and policy wording, recording progress, recording a decision, and signing off and paying an approved claim. Preserve the queue's waiting, in-progress, waiting-for-sign-off and decided states. Payment is a separate operation, requires an amount, and is blocked until handler sign-off when the approved payout is over $1,000.

- [x] `uv run pytest -q` passes with backend tests covering seeded queue records and claim detail, all four queue states, decision persistence, and successful payment only after required sign-off.
- [x] Backend tests verify a payout of exactly $1,000 can be paid without sign-off, a payout over $1,000 cannot be paid before sign-off, and a payout cannot be paid above the approved amount.
- [x] API tests verify every operation has an `operation_id`, one-line docstring and no optional inputs, and that claim detail includes the relevant policy, customer history and wording.
- [x] A repository search of the backend implementation finds no reference to `data/evals` or files beneath it; queue API results contain no evaluation data.

## Phase 2: Claim decision agent

Replace the hello-world tool with backend-backed tools to fetch claim context, record step-by-step progress, record a final approve/decline/refer decision with payout and reason, and request handler sign-off where required. Give the agent the policy wording and instructions to decide from it only, explain the decision in two or three sentences with the relevant section, and never initiate payment. Keep the single-claim `run(claim_id, thread_id)` entry point and support an injected stub model for tests.

- [x] `uv run pytest -q` passes with stub-model tests verifying the agent uses backend tools, records progress and a decision, and does not read local business data or call payment operations.
- [x] Agent tests verify its prompt/context includes policy wording and excludes claims manual and evaluation data.
- [x] Agent decision schema accepts only approve, decline or refer; approve requires a valid nonnegative payout, and reasons cite a policy section in two or three sentences.
- [x] Agent tests verify an approved payout over $1,000 enters waiting-for-sign-off and no payment is made by the agent.

## Phase 3: Handler dashboard

Replace the health page with a claims workspace using the UnderCover brand. Show the queue and each claim's current state, provide a full claim view with decision and reasons, show progress as the agent works, and expose the agent's instructions read-only. Provide handler controls for required sign-off and the separate payment operation; do not add sign-in or customer messaging.

- [x] `npm run check:ts` passes, including dashboard tests for queue rendering, all four states, claim detail, decision reasons, progress, and read-only instructions.
- [x] Dashboard tests verify sign-off and payment controls call their corresponding backend operations and are unavailable when the claim is not eligible.
- [x] The dashboard displays US dollar amounts and uses the brand's colors, typography, light surfaces, rounded panels and plain business labels.

## Phase 4: Queue and agent workflow

Connect the dashboard and backend to the agent workflow so a handler can start work on a waiting claim, see it move through in-progress and waiting-for-sign-off or decided, and open another claim without losing the selected claim's detail. Ensure claim decisions, progress and payment status remain consistent after reload.

- [x] Backend and dashboard tests cover starting a waiting claim, preventing duplicate concurrent work on the same claim, and reflecting progress and final status through API responses.
- [x] Dashboard tests verify starting work updates the queue and the selected claim's activity feed without a manual refresh.
- [x] API tests verify a decline or referral cannot be paid, and a decision cannot be overwritten by another completed run.

## Phase 5: End-to-end handler journeys

Replace the health-only browser check with Playwright coverage of the pilot's primary handler journeys, using deterministic stubbed agent behavior so no test calls a model.

- [x] `npm run e2e` passes for opening the queue, inspecting a claim, starting agent work, seeing progress and a decision, and handling an over-$1,000 approval through sign-off and payment.
- [x] Playwright verifies an over-$1,000 payment attempt is blocked before sign-off and succeeds after sign-off.
- [x] Playwright verifies instructions are visible but cannot be edited, and that no sign-in or customer messaging flow appears.

## Phase 6: Full checks and operating instructions

Document how to start the pilot and its handler workflow in `docs/STATUS.md`. Run the complete project check suite and fix failures without weakening thresholds or disabling checks.

- [x] `npm run check` exits successfully, including Python lint, format, type and unit checks, TypeScript lint, format, type and unit checks, and Playwright.
- [x] Following the commands in `docs/STATUS.md` on Windows starts the backend and dashboard, and the queue and claim detail load in the browser.
- [x] A test claim demonstrates the complete approve/sign-off/pay path, while an amount at or below $1,000 demonstrates payment without sign-off.
