# UnderCover claims pilot

A handler should be able to follow a claim from the queue to a policy-backed decision and see whether payment needs their approval. The pilot uses the 25 queue claims and the policy wording alone.

Six phases, each leaving something that runs: the records, the rules, the dashboard, the agent, live progress and the complete pilot. The payment rule comes before the agent so that the block never depends on the agent behaving. The dashboard comes before the agent so that every state can be reviewed with synthetic outcomes, without a model.

## Choices for review

| Choice | Why |
| --- | --- |
| The standard library's `sqlite3`, one connection per request. Seed records stay as JSON in their rows. Status, decisions, payments and events get real columns. | The records are read whole and never edited, so an ORM would add code without adding safety. |
| Cents in the database, dollars in the API. Requests reject more than two decimal places. | The seed, the wording and the agent all speak dollars. Integers make the $1,000.00 comparison exact. |
| `run()` starts the claim in code, before the model is called. The model gets five tools with no claim id argument. | The model cannot skip the start, choose another claim or sign off. |
| The system prompt is the instructions followed by the policy wording, both fetched from the API. | The wording is short enough to fit and the model can never forget to read it. |
| The backend writes an event for every state change. The agent posts one for each record it reads. | A state and its event commit together, so the timeline cannot disagree with the status. |
| The dashboard polls every two seconds while visible. Pages are hash routes: `#/`, `#/claims/CLM-1001` and `#/instructions`. | The agent runs in a separate process. Polling needs no streaming code, and hash routes need no router. |
| End-to-end tests walk a claim through the real API in the agent's order. Pytest covers the agent with a stub model. | No test needs a model or a second stub process. The live run in phase 6 joins the two halves. |

### Files

- `backend/`: `main.py` (routes), `models.py` (Pydantic), `db.py` (schema and queries), `seed.py` (seeds and resets) and `instructions.md`
- `agent/`: `main.py` (`run`, the model and the prompt), `tools.py` and `__main__.py` (the command line)
- `dashboard/src/`: `api.ts` (types and calls), `theme.css` (the DESIGN.md tokens), and components for the queue, claim file, decision, sign-off, timeline and instructions
- `e2e/`: the pilot's tests, replacing the health page test

### API

Every operation has an `operation_id`, a one-line docstring and required inputs only.

| Operation | Route | Body |
| --- | --- | --- |
| `health` | `GET /api/health` | |
| `list_claims` | `GET /api/claims` | |
| `get_claim` | `GET /api/claims/{claim_id}` | |
| `list_handlers` | `GET /api/handlers` | |
| `get_instructions` | `GET /api/instructions` | |
| `get_policy_wording` | `GET /api/policy-wording` | |
| `start_claim` | `POST /api/claims/{claim_id}/start` | |
| `record_event` | `POST /api/claims/{claim_id}/events` | `step` |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | `outcome`, `payout`, `calculation`, `reason`, `policy_section` (1 to 12) |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | `amount` |
| `release_claim` | `POST /api/claims/{claim_id}/release` | `reason` |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | `handler_id` |

An unknown claim returns 404, an action the claim's state does not allow returns 409 and an invalid body returns 422. A 404 or 409 explains itself in `detail`.

Every claim action returns the updated `Claim`. Amounts are dollars as JSON numbers, dates are `YYYY-MM-DD` and times are ISO 8601 in UTC.

```ts
type Status = "waiting" | "in_progress" | "waiting_for_sign_off" | "decided";

// GET /api/claims returns ClaimSummary[]
interface ClaimSummary {
  claim_id: string;
  claim_type: string; // as in the seed, such as "trip_delay"
  incident_date: string;
  incident_location: string;
  summary: string;
  amount_claimed: number;
  status: Status;
}

interface Claim extends ClaimSummary {
  submitted_on: string;
  story: string;
  items: { description: string; category: string; amount: number }[];
  documents: { name: string; type: string; content: string }[];
  policy: Policy; // the record in policies.json
  plan: Plan; // the policy's plan in plans.json
  add_ons: AddOn[]; // the policy's add-ons in plans.json
  customer: Customer; // the record in customers.json
  decision: {
    outcome: "approve" | "decline" | "refer";
    payout: number;
    calculation: string;
    reason: string;
    policy_section: number;
    decided_at: string;
  } | null;
  payment_status: "none" | "due" | "on_hold" | "paid";
  payment: { amount: number; paid_at: string } | null;
  sign_off: { handler_id: string; handler_name: string; signed_at: string } | null;
  events: { event_id: number; kind: EventKind; message: string; created_at: string }[];
}

type EventKind =
  | "started" | "step" | "decided" | "payment_blocked" | "paid" | "signed_off" | "released";

// GET /api/handlers returns Handler[]
interface Handler { handler_id: string; name: string; role: string; can_approve_over_limit: boolean }

// GET /api/instructions and GET /api/policy-wording
interface Text { text: string }
```

## 1. Load the queue and expose claim records

Seed a local SQLite database when it is empty, preserving the order in `claims.json` and turning the seed's `open` status into Waiting. The database is `backend/undercover.db`, or the path in `DATABASE_PATH`. Seed from an explicit list: `claims.json`, `policies.json`, `customers.json`, `plans.json`, `handlers.json`, `company.json` and `policy_wording.md`, read as UTF-8.

`company.json` also holds figures from the claims manual, such as the meal allowance without receipts. Take only the payout approval limit from it.

Decided claims are final, so `uv run -m backend.seed` resets the queue. It replaces the rows in one transaction, because Windows cannot delete a database file that the backend has open.

- [x] Run `uv run pytest backend/tests -q` against temporary databases. Verify that restarting preserves existing state and creates no duplicate claims, and that a reset returns a changed claim to Waiting.
- [x] Start `npm run dev`. On port 8000, `GET /api/health` returns 200 and `GET /api/claims` returns 25 waiting claims in source order, starting with CLM-1001.
- [x] `GET /api/claims/CLM-1001` returns the Rome trip delay, $420.00 in items, story, dates, documents, POL-2001, the Premium plan's terms, add-ons and CUS-3001 with one previous claim. An unknown ID returns 404.
- [x] `GET /api/policy-wording` matches `data/policy_wording.md`, and `GET /api/handlers` returns the three handlers.
- [x] Seeding succeeds from a temporary folder holding only the seven files. `git grep -nE "evals|claims_manual|knowledge|security" -- backend agent ":!*/tests/*"` finds nothing, and no response carries the claims manual's figures.
- [x] Fetch `/openapi.json`. A test verifies that every operation has a unique `operation_id` and a description, and that every parameter and body field is required.

## 2. Enforce decisions and payment rules in the backend

Keep the decision separate from payment so a valid large approval retains its outcome. Use SQLite transactions for state changes and a unique payment record per claim. All payments are simulated.

| Action | From | Resulting queue status | Payment |
| --- | --- | --- | --- |
| Start | Waiting | In progress | None |
| Release | In progress | Waiting | None |
| Decline or refer | In progress | Decided | None |
| Approve up to $1,000.00 | In progress | Decided | Due, until a separate payment request |
| Approve over $1,000.00 | In progress | Waiting for sign-off | On hold |
| Handler signs off | Waiting for sign-off | Decided | Paid once, for the approved payout |

A payment must equal the approved payout, so a large approval cannot be paid in parts. Sign-off requires a handler whose record has `can_approve_over_limit`, and records the sign-off and the payment in one transaction. With no sign-in, handler selection records attribution only.

Each change writes its event in the same transaction. A payment refused because it needs sign-off also writes one, so handlers can see that the agent tried.

- [x] Run `npm run check:python`. Verify only one of several concurrent starts succeeds, and that repeated starts, decisions on a claim that is not in progress and decision overwrites return 409.
- [x] Invalid decisions return 422: a missing field, an empty reason, an unknown outcome, a section outside 1 to 12, a payout with three decimal places, an approval of zero and a decline or referral with a payout.
- [x] Payment requests on declined, referred, waiting and in-progress claims return 409. Exactly $1,000.00 succeeds without sign-off.
- [x] For a $1,000.01 approval, direct requests for $1,000.01 and $1,000.00 both return 409, leave zero payments and add a blocked payment event. Repeat with a different limit in the seeded company settings to verify it is read from there.
- [x] Unknown handlers, a handler without the approval right, premature sign-off, mismatched amounts and duplicate requests cannot release funds. A valid sign-off records the handler, time and exactly one payment for $1,000.01. Restart the app and verify it persists.
- [x] Events return in order with their times. A released claim can be started again and keeps its earlier events.

## 3. Give handlers a working dashboard

Follow [the claims manifest design brief](https://github.com/clccmatteo/undercover/blob/week1day3-matteocolucci.com/docs/DESIGN.md) for composition, reference studies, tokens and screenshot review. Load the three fonts from Google Fonts and follow the system's light or dark setting.

Build the queue, claim file and read-only instructions in React with strict TypeScript. Write the first version of `backend/instructions.md` in this phase, since the page shows it. It covers the agent's role, the checks to make against the wording, the payment steps in section 10, when to refer, and recording one decision and then paying it. It holds nothing from the claims manual. Below the instructions, the page shows the policy wording the agent receives with them.

A cited section opens inline from the wording. Show instructions and wording as plain text with their line breaks, with no Markdown library.

- [x] Render the Rome claim and a separate pending payment fixture at 1440 × 900 and 390 × 844. Verify the manifest, selected file, evidence and inline review against DESIGN.md before extending to every state.
- [x] Run `npm run check:ts`. Cover loading, error and empty states, the four status labels, USD formatting such as $1,250.00, the sign-off filter and the sign-off controls with Vitest.
- [x] With `npm run dev` and Playwright MCP, open `http://localhost:5173/`. Verify queue order, open CLM-1001 by keyboard, inspect all items, documents, customer history and policy details, then return to the queue. Reload `#/claims/CLM-1001` and verify the same file opens.
- [x] In a scratch database, inspect approved, declined and referred examples. Verify reasons, section, calculation and payment state. Only a pending approval offers handler selection and sign-off. Sign off, reload and confirm the new state survives.
- [x] Compare the instructions page with `GET /api/instructions` and verify there is no editor. Check readable labels, amounts and focus indicators at narrow and desktop widths in light and dark modes.

## 4. Run the agent on one claim

Keep `run(claim_id, thread_id)` and the injectable test model. Use LangChain's `create_agent` with OpenRouter, defaulting to `openai/gpt-6-luna` at low reasoning effort and respecting `MODEL_NAME`. Read the backend's address from `BACKEND_URL`, defaulting to port 8000.

`run()` starts the claim, builds the prompt from the API and invokes the agent. When the agent finishes without recording a decision, fails or is interrupted, `run()` releases the claim with a short reason.

| Tool | What it does |
| --- | --- |
| `read_claim` | The story, dates, items and documents |
| `read_policy` | The policy, trip, travelers, add-ons and plan terms |
| `read_history` | The customer's name and previous claims, without contact details or date of birth |
| `record_decision` | Records the outcome, payout, calculation, reason and section |
| `pay` | Requests payment of an amount |

When the backend refuses a decision or payment, the tool returns the backend's explanation, so the model can correct an invalid decision or stop at a blocked payment.

- [x] Run `uv run pytest agent/tests -q` with a scripted model and the real backend in process. Verify the supplied thread ID reaches LangChain, the system prompt holds the API's instructions and wording in full, and no prompt or tool result holds the customer's email, phone, address or date of birth.
- [x] Exercise approve, decline and refer. Verify each stored decision matches the script and that the timeline lists the records read, the decision and the payment in order.
- [x] Confirm a small approval triggers one payment for the recorded amount. A large approval stays pending even if the stub tries to pay. Verify the tool list is exactly the five above and none takes a claim id, path or handler.
- [x] Script an invalid decision followed by a valid one, and a run that ends with no decision. The first is decided once. The second returns to Waiting with a visible event.
- [x] Test `uv run -m agent CLM-1001` through the CLI entry point with a stub. Expect one line with the claim ID, outcome, amount and payment status, with all other claims unchanged. A claim that is not waiting prints why and exits with code 1.
- [x] Run `uv run -m agent CLM-1001` live once against a scratch database. It records a decision with a reason of two or three sentences and a numbered section. Fix the instructions if it does not.

## 5. Show live progress and work the queue

Poll the queue and the open claim, and draw the timeline from recorded events. Show concise actions and results without exposing private reasoning or raw model messages.

`uv run -m agent` works every waiting claim in queue order, each on its own thread ID. One claim's failure is recorded and the run moves on. A missing API key stops the run before any claim starts.

- [x] With Playwright MCP, post a claim's steps to the API one at a time. See Waiting change to In progress, then see the records read, decision and payment or sign-off status appear without refreshing. Reload and verify the same ordered timeline without duplicates. Verify polling stops while the page is hidden.
- [x] Exercise `uv run -m agent` with a stub and a mixed queue. Verify one output line per waiting claim in queue order, distinct thread IDs, and no work on in-progress, pending or decided claims. A second run reports no waiting claims.
- [x] Simulate a model failure before the decision. Verify a visible failure event, return to Waiting for a later run and continued processing of the next claim without an immediate retry.
- [x] Simulate a failure between the decision and the payment. The decision stands, the dashboard shows Approved and not paid, and a later request to the payment operation pays it once.
- [x] Run `npm run check:python` and `npm run check:ts`. Verify both pass with no external model calls.

## 6. Verify the complete pilot

Isolate the end-to-end tests first. Today `playwright.config.ts` reuses whatever is running on ports 8000 and 5173, so a test that signs off a claim would change the working queue. Give the tests their own backend on 8001 and dashboard on 5174, with `reuseExistingServer` off, `DATABASE_PATH` set to `e2e/e2e.db` and a reset before the backend starts. Vite's proxy reads `BACKEND_URL`. Each test that changes a claim uses its own claim.

Document setup, startup, the reset, both agent commands and expected results in `docs/STATUS.md`.

- [x] Complete the DESIGN.md render review, including the 320 px stress test. Fix visual failures and share paired desktop and phone screenshots of the queue, file and sign-off flow.
- [x] Run `npm run e2e` twice with `npm run dev` also running. Verify the queue, live steps, full decision, instructions and all three outcomes pass on both runs, and that the working queue is unchanged.
- [x] Follow a large approval in Playwright MCP. Confirm a direct payment fails, sign off as a handler, reload and verify one payment. Inspect a separate $1,000.00 approval that completed without human action.
- [x] Run `uv run -m agent` live on all 25 claims against a scratch database. Every claim ends Decided, Waiting for sign-off or Waiting with a failure event, and none is left In progress. Report how many finished without sign-off, how many needed it, how many failed and any approval left unpaid.
- [x] Compare four of those decisions with the policy wording. These expectations come from reading the claims against the wording, not from the answer key. Report any difference. Improve the instructions only with rules the wording supports, never with an answer to a particular claim.

| Claim | Expected from the wording |
| --- | --- |
| CLM-1001 | Approve $420.00 under section 3. A 19 hour crew delay passes Premium's 6 hours, and the total is under $800. Paid without sign-off. |
| CLM-1003 | Approve $3,750.00 under section 7. The $3,800.00 bill less the $50 deductible. Waits for sign-off. |
| CLM-1013 | Decline under section 3. A delay of 7 hours 5 minutes is short of Economy's 12. |
| CLM-1017 | Refer under section 5. The police report is still to come. |

- [x] Run `npm run check` from the root with `PYTHON_DOTENV_DISABLED=1` and no `OPENROUTER_API_KEY`, so that no test can reach a model. Require formatting, lint, type checks, pytest, Vitest and Playwright to pass with the existing 80% coverage gates intact.
- [x] Leave the working queue reset, with 25 waiting claims.

## While implementing

Add tests in each phase, check off verified items, update `docs/STATUS.md` and commit each phase with hooks enabled. Commit only the product's files, since the lab and setup notebooks have their own uncommitted changes.

Live runs happen only where a criterion says so: one claim in phase 4 and the queue in phase 6, plus a repeat if the instructions change. They use the key and model in `.env`.

## Out of scope

- Sign-in, real payments, customer messages and the claims manual.
- Comparing decisions with the handlers' own in `data/evals/`. That waits until it is asked for, and the files stay unopened until then.
- Starting the agent from the dashboard. It runs from the command line.
- Rejecting or editing the agent's decision at sign-off. The spec asks only for sign-off, so a handler who disagrees leaves the payment on hold.
