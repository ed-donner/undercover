# UnderCover claims pilot

A handler can follow a claim from the waiting queue through a policy-based decision and, when needed, sign off on its simulated payment. The agent runs from the command line. The backend owns the queue, decisions and payment rules.

Use the existing Python 3.12, uv and Node 26 project. Build each phase in order, add tests with each change, check off verified criteria and update [STATUS.md](STATUS.md). Use temporary databases and stub models for tests. Keep the claims manual, evaluation data, sign-in, real payments and customer messages outside the pilot.

Verification used the project Playwright runner because the MCP server was unavailable. The same browser checks ran against local services.

## 1. Load the queue and expose claim records

Keep the FastAPI health route. Seed a local SQLite database in one transaction on first use. Preserve the source order explicitly so that later runs can skip completed work without reshuffling the queue. Load only claims, policies, customers, plans, handlers, the payout limit from company settings and the full policy wording. Store money in cents and expose exact USD amounts. Give every API operation a unique operation ID, a one-line docstring and required inputs only.

- [x] Run `npm run dev`. Confirm `GET /api/health` returns 200 with `{"status":"ok"}` and `GET /api/claims` returns 25 waiting claims in source order, starting with CLM-1001.
- [x] Verify `GET /api/claims/CLM-1001` returns the story, dates, location, three items totaling $420.00, documents, policy POL-2001, plan, add-ons and customer CUS-3001 with history. An unknown ID returns 404.
- [x] Check that `GET /api/wording` matches `data/policy_wording.md` and that the API exposes no arbitrary file access. Test startup with only the allowed inputs available.
- [x] Run `uv run pytest` and verify successful repeat startup without duplicates, rollback on a broken policy link and the OpenAPI contract.

## 2. Enforce decisions, sign-off and payment

Use separate operations under `/api/claims/{claim_id}`. A conditional start reserves a waiting claim for one run. Save the outcome, explanation, policy reference and payout calculation before accepting any payment. Track payment separately so a handler can distinguish approval from payment. Use a transaction and a unique payment record per claim.

| Decision | Queue state after decision | Payment |
| --- | --- | --- |
| Decline or refer | Decided | None |
| Approve up to $1,000.00 | In progress until paid | Agent requests the approved amount |
| Approve above $1,000.00 | Waiting for sign-off | Handler signs off, then the dashboard requests payment |

Sign-off records a selected handler against the stored decision. Only the dashboard offers sign-off. The payment operation checks the stored amount and sign-off on every call. Without sign-in, handler selection records attribution only. The pilot cannot verify identity.

- [x] Verify two concurrent `POST /start` calls produce one 200 and one 409. A second decision cannot overwrite the first.
- [x] Test `POST /decision` for all three outcomes. Reject invalid outcomes, missing reasons or references, negative amounts, fractions of a cent and nonzero payouts on referrals or declines with 422.
- [x] With synthetic approvals, verify `POST /pay` with the exact amount succeeds at $1,000.00. At $1,000.01 it returns 409 and writes no payment, even on a direct API call. A smaller requested amount cannot bypass the check.
- [x] Verify `POST /sign-off` accepts a known handler only for a pending approval. Sign-off alone creates no payment. Paying the approved amount then returns 200 and moves the claim to decided.
- [x] Run `npm run check:python`. Verify unpaid, declined and referred records survive restart, payments without approval fail, and concurrent or repeated requests create at most one payment.

## 3. Run the agent on one claim

Keep `run(claim_id, thread_id)` and the injectable test model. Use LangChain `create_agent` with OpenRouter, defaulting to `openai/gpt-6-luna` with low reasoning effort and honoring `MODEL_NAME`. Fetch instructions from `GET /api/instructions`. Fetch the current claim and wording through the API. Give the model a decision tool. Let the runner request eligible payments separately. Keep sign-off outside the agent.

Instruct the agent to read the evidence, policy, plan, history and wording. Apply exclusions, waiting periods, item limits, offsets, deductibles and benefit caps in policy order. Refer unresolved cases. Require two or three sentences, a relevant section and a calculation for approvals. Record observable actions and results as ordered events so handlers can follow progress without seeing private model reasoning.

- [x] Run `uv run pytest agent backend`. With a stub model, verify the supplied thread ID, both model configurations and API-only access to business records and instructions. No test needs an OpenRouter key.
- [x] Trace a synthetic Premium baggage claim with one eligible $400 item and $20 carrier reimbursement. Verify the fixture and recorded calculation show $300 less $20 less $50, yielding $230 under sections 1, 5 and 10. Check the explanation and payment request.
- [x] Exercise decline, missing evidence leading to referral, and approval over the limit. Verify no payment request for these paths and no sign-off tool.
- [x] During a paused stub run, verify `GET /api/claims/{claim_id}/events` shows completed steps before the decision. Check that events stay in order and exclude credentials, raw prompts and unrelated customer records.

## 4. Work the queue from the command line

Use one runner for single claims and batches. Read waiting IDs in backend order and allocate a fresh thread per claim. Bound HTTP and model calls. Report errors per claim and continue the batch when possible. On a handled failure before decision, release the reservation. After a saved approval, retry only the outstanding payment after checking its status. Document recovery for an interrupted process so a restart never silently replaces a decision.

- [x] In CLI tests with a stub model, exercise `uv run -m agent CLM-1001`. Verify one claim changes, output includes its ID and outcome, and an unknown ID produces a clear error and nonzero exit.
- [x] Exercise `uv run -m agent` with mixed states. Verify each waiting ID appears once in queue order, other claims stay unchanged and an empty queue reports zero processed with exit code 0.
- [x] Simulate a model timeout and a lost payment response. Verify the next waiting claim runs, the batch reports failure, and recovery preserves the original decision and at most one payment.
- [x] Run `npm run check:python` and document both commands, prerequisites, expected output and recovery steps in `docs/STATUS.md`.

## 5. Give handlers a live dashboard

Replace the health screen with a React queue and claim detail view in strict TypeScript. Poll the backend while work is active and refresh the queue to detect CLI starts. Show the decision, calculation, reference, event history and payment status together. Provide a read-only instructions view. Use [BRAND.md](BRAND.md) for fonts, colors, rounded panels, US copy and currency in light and dark modes.

- [x] Run `npm run check:ts`. Cover loading, empty and error states, refresh, claim switching and failed sign-off. Verify a late response cannot replace the selected claim.
- [x] With `npm run dev` and Playwright, open `http://localhost:5173`. Inspect the queue, all four state labels and CLM-1001 at desktop and narrow widths. Confirm $420.00, readable documents, policy and history, keyboard navigation and both color schemes.
- [x] In Playwright, watch a paused stub run advance without a reload. Compare the instructions view with the API response and confirm there are no edit controls.
- [x] Select a handler and sign off on a pending payout. Confirm the dashboard shows decided only after payment succeeds. Simulate a failed payment and verify retry is available without a second sign-off.

## 6. Verify the complete pilot

Replace the skeleton browser test with repeatable workflows against an isolated backend and a stub model. Keep the existing cross-platform root commands. Use the real API for state changes so the browser tests exercise the payment gate.

- [x] Run `npm run e2e` twice. Verify approval, decline, referral and sign-off workflows pass on both runs without changing the developer's queue or calling OpenRouter.
- [x] In Playwright, reload a pending claim, complete sign-off and reopen it. Verify the decision, handler, event order and single simulated payment persist.
- [x] Run `npm run check`. Confirm formatting, lint, type checks, pytest, Vitest and Playwright pass with the existing 80% coverage requirements intact.
- [x] Review the final diff and verify `docs/STATUS.md` covers setup, startup, both CLI modes, tests, local data location and recovery. Document how to stop the services and restore a saved SQLite database with services stopped.
- [x] Record the validation boundary in the handover. Stub tests verify workflow and example calculations. Measuring model agreement with handlers on decisions and payouts requires a later, separately authorized evaluation.
