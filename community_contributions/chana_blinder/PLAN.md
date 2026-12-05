
## About

My implementation of Ed Donner's UnderCover pilot
(Week 1, Day 3), with minor QA and usability improvements.

[Hanna Blinder — GitHub repository](https://github.com/byakushka-cmd/undercover/tree/chana_Blinder/day_3)

# UnderCover claims pilot plan

The pilot lets the UnderCover Agent work 25 seeded claims in queue order. Handlers can follow the run, inspect each decision and sign off on payouts over $1,000. The CLI and dashboard use the same FastAPI service and SQLite database.

## System architecture

```mermaid
flowchart LR
    Seed[Operational seed data and policy wording] -->|Load on startup| API[FastAPI backend]
    Dashboard[React handler dashboard] -->|Read claims and submit sign-off| API
    Agent[Python CLI and LangChain agent] -->|Read context and submit decisions| API
    Agent -->|Invoke model| OpenRouter[OpenRouter]
    API -->|Store workflow records| Database[(SQLite)]
```

FastAPI owns claim state and enforces sign-off before an over-limit payment. The agent applies the policy wording and proposes the decision. The dashboard displays the saved state and submits handler actions through the API. Both clients use the separate payment operation for simulated payments.

## Implementation phases

| Phase                        | Working result                                                                            |
| ---------------------------- | ----------------------------------------------------------------------------------------- |
| 1. Data and read API         | The seeded queue and policy context are available through FastAPI.                        |
| 2. Claim workflow            | The backend enforces valid decisions, sign-off and simulated payment.                     |
| 3. Agent and CLI             | A single claim or the waiting queue can run through LangChain.                            |
| 4. Dashboard                 | Handlers can browse claims, follow live activity and view agent instructions.             |
| 5. Handler actions           | A handler can sign off and retry a failed simulated payment.                              |
| 6. Verification and handover | The automated checks cover the full workflow and `docs/STATUS.md` explains how to run it. |

**Baseline check.** Phase 1 resolved three pre-existing Ruff formatting failures under `community_contributions/msr_sajid/` through formatting changes. At the end of each implementation phase, verify its checklist, update `docs/STATUS.md` and commit as described in `docs/PROCESS.md`.

## Phase 1 — Seed SQLite and expose the read API

### Goal

Make the queue and its supporting records available from a fresh backend startup. Preserve the order of `data/claims.json`, which differs from submission-date order.

### Architecture

- Keep route registration in `backend/main.py`. Put SQLite schema, seed and queries in `backend/store.py`, and define the API response models in `backend/schemas.py` using Pydantic. Initialize the schema and seed from the FastAPI lifespan. Use `undercover.sqlite3` in the repo root by default and `UNDERCOVER_DB` to point each test at a temporary file.
- Seed `plans`, `customers`, `policies`, `claims` and `handlers` from the corresponding JSON files. Store primary keys and relationships as columns, and keep nested source fields such as trips, documents and prior claims in JSON. Store `queue_position` on each claim and translate source status `open` to `waiting`. Insert the data in one transaction on a new database and enable SQLite foreign keys on each connection.
- Read only the required company settings from `company.json` and use the full `policy_wording.md`. Parse numbered wording headings for citation validation. Convert USD amounts at the boundary using decimal arithmetic and use integer cents for API money fields and SQLite payout comparisons. Load seed files by name. The API serves operational records and the published wording.

| Operation                                        | Successful response                                                                                                                            |
| ------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /api/health` (`health`)                     | `200` with `{"status":"ok"}`                                                                                                                   |
| `GET /api/claims` (`list_claims`)                | `200` with summaries ordered by `queue_position`, including ID, summary, `amount_claimed_cents` and status. Phase 2 adds the decision outcome. |
| `GET /api/claims/{claim_id}` (`get_claim`)       | `200` with the full claim, customer and prior claims, policy, plan and add-ons. Phase 2 adds workflow records.                                 |
| `GET /api/policy-wording` (`get_policy_wording`) | `200` with `version` and full Markdown `text`                                                                                                  |

### Success criteria

- [x] `uv run pytest -q` passes the seed and read API tests with the required Python coverage.
- [x] `GET /api/health` returns `200` and `{"status":"ok"}`. On a fresh database, `GET /api/claims` returns exactly 25 distinct IDs in source order, from `CLM-1001` to `CLM-1025`, all **Waiting**.
- [x] `CLM-1001` returns `amount_claimed_cents` of `42000`, its story, three items, four complete documents, the Premium policy and trip, and customer history. An unknown ID returns `404`. The loaded plans include Economy, Premium and First.
- [x] The wording response contains version 2026.1 and all 12 numbered sections. A seed test proves the loader uses only the approved operational files. Route tests confirm that neither held-out claims, handler answers nor the claims manual are exposed.
- [x] Reopening the same SQLite file preserves the queue and existing changes. A failed first import rolls back the entire seed. Pytest uses a temporary database per test.

## Phase 2 — Enforce decisions, sign-off and payment in FastAPI

### Goal

Make the backend the source of truth for workflow permissions. A payment over $1,000 requires a recorded handler sign-off, including when a caller submits a payment directly to the API.

### Architecture

- Extend the claim status beyond `waiting` and add `active_thread_id`. Store `decisions`, `sign_offs` and `payments` in separate tables with a unique `claim_id` in each. Store decisions with outcome, `payout_cents`, reason, policy section and wording version. Store sign-offs with the eligible handler and timestamp. Store simulated payments with the paid amount and timestamp.
- Persist `claim_activity` as ordered rows with an event ID, claim ID, thread ID when applicable, event type and UTC time. Write transition events in the same transaction as the state change. The claim detail response includes the decision, sign-off, payment and ordered activity. Fields for records that do not exist are `null`.
- Claim a waiting row with a conditional update. A repeated start with the owning `thread_id` returns the active claim. Require that thread ID to decide, release or add run activity. Releasing a failed run before decision returns the claim to **Waiting** and retains its activity. For payment, use `BEGIN IMMEDIATE` to acquire SQLite’s write lock before checking the stored approval, exact amount and required sign-off. Repeating a successful payment for the same amount returns the existing payment record.
- Use unique explicit `operation_id` values, one-line docstrings and required operation inputs. Use `404` for unknown records, `422` for invalid input, and `409` when the current state or stored amount prevents the operation.

All claim workflow `POST` paths below are relative to `/api/claims/{claim_id}`.

| Route and operation ID                | Required body                                                                | Successful result                                      |
| ------------------------------------- | ---------------------------------------------------------------------------- | ------------------------------------------------------ |
| `POST /start` (`start_claim`)         | `thread_id`                                                                  | `200` with the claim **In progress**                   |
| `POST /release` (`release_claim`)     | `thread_id`                                                                  | `200` with the claim **Waiting**                       |
| `POST /decision` (`record_decision`)  | `thread_id`, `outcome`, `payout_cents`, `reason_sentences`, `policy_section` | `200` with the saved decision and new status           |
| `POST /sign-off` (`sign_off_claim`)   | `handler_id`                                                                 | `200` with the saved sign-off and **Decided** status   |
| `POST /payment` (`pay_claim`)         | `amount_cents`                                                               | `200` with the simulated payment                       |
| `GET /api/handlers` (`list_handlers`) | None                                                                         | `200` with handler IDs, names and sign-off eligibility |

| Decision             | Payout in cents      | Status after decision    | Payment rule                                                         |
| -------------------- | -------------------- | ------------------------ | -------------------------------------------------------------------- |
| `decline` or `refer` | `0`                  | **Decided**              | Ineligible for payment                                               |
| `approve`            | `1` through `100000` | **Decided**              | Immediate simulated payment allowed                                  |
| `approve`            | `100001` or more     | **Waiting for sign-off** | Eligible handler sign-off moves it to **Decided** and allows payment |

### Success criteria

- [x] `uv run pytest -q` passes the workflow and payment API tests using temporary SQLite files.
- [x] An identical start retry returns the active claim and writes one start event. A competing thread gets `409` and cannot decide or release it. The owning thread can release a failed claim before decision. Claim status and activity persist on restart.
- [x] An approval requires a positive integer payout. Decline and refer require zero. The decision accepts two or three nonempty reason sentences and a numbered section present in the wording. Tests reject invalid outcomes, payouts, reason counts, and section numbers.
- [x] Payment tests exercise `99999`, `100000` and `100001` cents. The first two approvals are payable immediately. A direct request on the third returns `409` before sign-off, even with a lower amount, and inserts no payment. Eligible sign-off followed by payment for `100001` succeeds.
- [x] Tests reject an unknown or ineligible handler, sign-off outside the pending state, payment on undecided, declined or referred claims, and a payment amount different from the stored payout. Duplicate and concurrent payment requests produce one payment row.
- [x] `/openapi.json` exposes every operation under its unique ID with required inputs. Missing required fields return `422`.

## Phase 3 — Connect LangChain and add the CLI

### Goal

Run one claim end to end through `run(claim_id, thread_id)` and reuse that entry point for the queue command.

### Architecture

1. Keep `agent/main.py` as the runner and use an HTTP client for the backend. Start the claim with its thread ID. Fetch the full claim and the numbered wording through the read API before invoking the model. Build the model input from the story, items, documents, policy, plan, claim history and wording. This gives every run the required context even if the model would have skipped a read tool.
2. Move the model instructions to the backend and expose them at `GET /api/agent-instructions` (`get_agent_instructions`), returning `200` with `text`. Pass that exact text to `create_agent`. Direct the model to check eligible benefits and evidence, apply limits and add-ons, deduct other compensation and the applicable deductible in wording order, and refer when evidence or judgment is needed.
3. Give `create_agent` one `record_decision` tool. Bind the claim and thread IDs in the runner and pass the model-provided decision fields to the backend. Keep `OPENROUTER_API_KEY` and `MODEL_NAME` in the existing configuration path. Use `openai/gpt-6-luna` with low reasoning effort by default and keep the environment override.
4. Send `claim_read` and `policy_wording_read` events from the runner after successful reads through `POST /api/claims/{claim_id}/activity` (`record_claim_activity`). It requires `thread_id` and `event_type`, validates the event against those two values, and returns `201` with the stored event. Backend transitions emit start, decision and failure events. The timeline contains observable actions with timestamps.
5. Use the stored outcome and API status to determine the next step. Call `/payment` for an approved decision already in **Decided** status. Release the claim if the run fails before a decision. If a decision or payment response is lost, use the claim detail response to check the saved state before retrying. An approval already saved stays available for payment retry.
6. Add `agent/__main__.py`. `uv run -m agent` loads the waiting IDs once and runs them sequentially in queue order, with a fresh thread ID per claim. It reports a failed claim, proceeds to the next, and exits nonzero if any fail. `uv run -m agent CLM-1001` attempts only that ID.

### Success criteria

- [x] A scripted `GenericFakeChatModel` exercises the runner with a FastAPI test client and verifies that the model receives the claim evidence, policy, history and full wording before submitting its decision. The instructions sent to LangChain match the API response exactly. The runner makes no filesystem reads for claims or instructions.
- [x] A policy-grounded fixture for `CLM-1001` records a `42000`-cent approval with section 3 and a simulated payment. Other fixtures cover a decline, a referral for missing evidence, a capped or deductible-adjusted approval, and an over-limit approval that awaits sign-off.
- [x] With a scripted model, `uv run -m agent` reports claims in waiting-queue order and exits `0` on success. A second run against an empty waiting queue reports no work and exits `0`. `uv run -m agent CLM-1001` reports and updates only `CLM-1001`. An unknown ID or failed claim produces a nonzero exit. A queue run continues after an individual failure. A model failure before decision releases the claim. A failed payment preserves the decision.
- [x] Model-construction tests verify the default OpenRouter model, low reasoning effort and a `MODEL_NAME=openrouter/free` override. Tests make no model calls.

## Phase 4 — Build the dashboard and live activity view

### Goal

Let a handler review the queue, inspect the complete evidence and decision, follow an active claim, and read the agent’s instructions.

### Architecture

- Keep the React/Vite app and its `/api` proxy. Use hash routes for the queue, `#/claims/{claim_id}` for detail and `#/instructions` for the read-only prompt. Put typed `fetch` calls in `dashboard/src/api.ts`. The queue shows the actual outcome on completed rows and the workflow status on active rows. The backend keeps the workflow status and outcome as distinct fields.
- Show claim ID, summary, amount and status in the queue. The claim detail view presents filing and incident details, story, item amounts, full document text, policy and trip, customer history, decision, reason, citation, and sign-off and payment state. Format cents with `Intl.NumberFormat` for USD.
- Poll the queue and the selected claim once per second so a waiting claim can change to in progress without a reload. Fetch only one selected claim at a time, cancel stale requests on selection or navigation, and use the server’s event IDs to preserve timeline order. Show loading, empty and error states. Apply the typography, semantic colors and focus styles in `docs/BRAND.md`.

### Success criteria

- [x] In a browser, `#/claims` shows USD amounts, the waiting, in-progress and pending sign-off labels, and Approved, Declined or Referred on completed rows. Selecting `CLM-1001` and opening `#/claims/CLM-1001` directly both show the complete evidence and the saved decision, rationale and citation.
- [x] With a stubbed run paused before decision, the selected claim changes to **In progress** and displays the context-read events before the final result. The final decision updates the queue and detail without reload. A browser reload preserves the timeline.
- [x] `#/instructions` displays the API text with no edit control. Browser checks at desktop and narrow widths verify keyboard navigation, visible focus and readable status text in light and dark mode. The shared dashboard opens without sign-in.
- [x] `npm run check:ts` passes. Vitest covers API loading and failure states, selection changes during polling, status and USD formatting, and the read-only instructions view.

## Phase 5 — Add handler sign-off and payment recovery

### Goal

Let a handler complete an over-limit approval and recover a failed simulated payment from the claim detail page.

### Architecture

1. For a claim **Waiting for sign-off**, fetch `/api/handlers`, list the eligible handlers, and show the approved amount beside the sign-off action. The selected handler ID identifies the sign-off in the shared pilot dashboard. The backend checks eligibility when saving it.
2. Post the selected `handler_id` to `/sign-off`. After success, send the saved payout in cents as `amount_cents` to `/payment`. Disable the action while requests are in flight and refresh claim detail and queue from the API after a response.
3. Show who signed and when, plus the recorded payment status. If payment fails after sign-off, show **Decided** and unpaid with a retry action. Show that same action for an unpaid approval at or below the limit. On refresh, derive the action from the saved approval, sign-off and payment fields so a browser interruption between the two requests is recoverable.

### Success criteria

- [x] A browser workflow signs off a `$1,000.01` approval and records one simulated payment of exactly `$1,000.01`. The claim moves to **Decided**, the queue shows **Approved**, and the detail retains the handler, time and payment after reload.
- [x] In a browser test, a `409` from `/sign-off` displays the error and sends no payment request. A temporary `/payment` failure after successful sign-off leaves a visible sign-off and unpaid state. Retrying after reload pays once without requiring another sign-off. Repeated clicks do not create duplicate records.
- [x] Test control visibility for waiting, in-progress, declined, referred, exactly `$1,000.00`, signed unpaid and paid claims. The retry action is available only for a payable unpaid approval. Payment and sign-off actions use SQLite and call no external payment or messaging services.

## Phase 6 — Verify end to end and document operation

### Goal

Prove the CLI, API and browser work together and leave a repeatable startup and verification guide.

### Architecture

- Extend the existing Playwright setup with isolated backend and Vite processes. Set `UNDERCOVER_DB` to a temporary SQLite file and point the Vite test proxy at that backend so the suite cannot reuse or write to a development queue. Drive the real runner with a scripted model from a test fixture. Use a fixture-controlled pause for in-progress checks and poll observable UI or API state for assertions.
- Run Pytest for storage, API and agent behavior, Vitest for component behavior, and Playwright for the integrated flow. Verify the browser views with Playwright MCP where available and use the repository’s Chromium suite otherwise. Keep any later evaluation against handler decisions separate from the app and its tests. Measure decision and payout agreement when that evaluation is authorized, with held-out claims outside the pilot queue.

### Success criteria

- [x] `npm run e2e` passes with the isolated database. It covers a normal approval and payment, approval waiting for sign-off, handler sign-off, decline, referral, live activity, and records that survive browser reload and backend restart.
- [x] `docs/STATUS.md` includes Python 3.12, Node 26, `uv sync`, `npm install`, `.env` with `OPENROUTER_API_KEY` and optional `MODEL_NAME`, `npm run dev`, both agent CLI commands, and `npm run check`. It explains the database path, handler sign-off and simulated payment. Startup and test commands are suitable for both macOS and Windows.
- [x] `npm run check` passes Ruff, Pyright, Pytest, ESLint, Prettier, TypeScript, Vitest and Playwright. Python and TypeScript meet their existing 80% coverage thresholds. Report the verification results, including any unchecked criterion.
