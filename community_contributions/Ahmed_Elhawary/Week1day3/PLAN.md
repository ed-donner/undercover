# Plan: the claims pilot

This plan builds what `docs/SPEC.md` asks for: the UnderCover Agent works the claims queue from the command line, and the handlers follow its work on the dashboard. It starts from the skeleton in `docs/STATUS.md` and takes six phases, each building on the last.

## Approach

- **One source of truth.** The backend owns the claims, the rules and the agent's instructions. The agent and the dashboard reach them only through the API. That is how the $1,000 rule holds even when the agent misbehaves: the backend refuses the payment, whatever the agent asks.
- **Data.** The business data is copied once from the reference project's `data/` into `data/` here, unchanged and with nothing written back to the reference project. The backend seeds SQL Server from it on first start. The seeder reads only the files it needs and never reads `data/evals/`, `data/security/`, `claims_manual.md` or `knowledge.json`, so none of it can reach the agent.
- **Claim states.** `waiting` → `in_progress` → `awaiting_sign_off` or `decided`. A claim moves to `awaiting_sign_off` when the agent approves a payout over the limit in `company.json` ($1,000.00), and to `decided` once a handler signs off. Every seeded claim (`open` in the data) starts as `waiting`, in the order of `claims.json`.
- **Payments.** Paying is its own operation that takes the amount. The backend accepts it only when the claim has an approve decision, the amount equals the approved payout, the claim is not waiting for sign-off, and it has not been paid. When a handler signs off, the backend pays the approved payout itself.
- **The agent.** A `Microsoft.Extensions.AI` `IChatClient` against OpenRouter with automatic function calling. Its tools are thin wrappers over the API. Its instructions are fetched from the API, and the policy wording is fetched and added to its prompt, since the wording is short and every decision needs it. Each tool call and the final decision are posted back as steps, so the dashboard can show the work as it happens.
- **Personal data.** The agent gets the customer's name and claim history, not their contact details or date of birth, which no decision needs.
- **Tests.** Backend tests run against a throwaway SQL Server database per test class, so they exercise the real provider, including the JSON columns. Agent tests use a scripted stub `IChatClient` and a stub HTTP handler; nothing calls a live model. Playwright runs against a fresh end-to-end database and plays the agent's part through the API.

Out of scope, as the spec says: the claims manual, sign-in, real payments and messages to customers. Scoring the agent against `data/evals/` also waits for a later brief.

## Phase 1: Foundations and data

Make the checks match `docs/PROCESS.md` before building on them, and bring in the data.

- `git init`, and a `prepare` script (`scripts/install-hooks.mjs`) that installs a pre-commit hook running the format, build, type and unit test checks.
- Enforce the 80% .NET line coverage (coverlet threshold), which `check:dotnet` collects but does not enforce today. Add the ESLint and Prettier config the dashboard's `check` expects.
- Copy `data/` from the reference project, and load `.env` from the repo root in the backend and the agent.
- Upgrade `Microsoft.Extensions.AI` from the 9.3 preview to the current stable release, which supports reasoning effort.
- Add a local `dotnet-ef` tool manifest, and a test helper that creates and drops a uniquely named database per test class.

Success criteria:

- [x] `git status` works at the repo root, and `.git/hooks/pre-commit` exists after `npm install`
- [x] `data/claims.json` has 25 claims, and `data/` matches the reference project file for file (`git diff --no-index` shows nothing)
- [x] A commit with a deliberately misformatted C# file is rejected by the hook; the fixed file commits
- [x] `npm run check` passes, and the .NET coverage step fails when the threshold is raised above actual coverage in a scratch run (then restored)
- [x] `dotnet test` creates and drops its test database; `sqllocaldb` shows no leftover `UnderCover_Test_*` databases

## Phase 2: Domain model, seeding and the read API

Store the business data and serve what the agent and the dashboard read.

- EF Core entities and an initial migration: `Plan`, `Company` settings, `Handler`, `Policy` (trip and travelers as JSON), `Customer` (previous claims as JSON), `Claim` (items and documents as JSON, `Status`, `QueuePosition`).
- A seeder that applies migrations and loads the data when the database is empty.
- Policy wording and agent instructions as files under `backend/Content/`, served as text. The first agent instructions go in now: work from the policy wording alone, approve, decline or refer, show the calculation, explain in two or three sentences and cite the section.
- Read operations, each with an `operationId` and a one-line summary, no optional inputs:

| Operation | Route | Returns |
|---|---|---|
| `ListClaims` | `GET /api/claims` | The queue in order: id, customer name, type, amount claimed, status |
| `GetClaim` | `GET /api/claims/{claimId}` | The claim in full, with its decision, steps and payment once they exist |
| `GetPolicy` | `GET /api/policies/{policyId}` | The policy with its plan's limits and add-ons |
| `GetClaimHistory` | `GET /api/customers/{customerId}/claim-history` | Name, customer since, previous claims |
| `GetPolicyWording` | `GET /api/policy-wording` | The wording as Markdown |
| `GetAgentInstructions` | `GET /api/agent/instructions` | The instructions as Markdown |
| `ListHandlers` | `GET /api/handlers` | The three handlers |

Success criteria:

- [x] `dotnet ef migrations list --project backend` shows the initial migration
- [x] Starting the backend on an empty database seeds it: `GET /api/claims` returns 25 claims, all `waiting`, `CLM-1001` first
- [x] `GET /api/claims/CLM-1001` returns 3 items totaling $420.00 and 4 documents
- [x] `GET /api/policies/POL-2001` returns plan `premium` with a $50.00 deductible and a $300.00 per-item limit
- [x] `GET /api/customers/CUS-3001/claim-history` returns one previous claim and no email, phone, address or date of birth
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] `GET /openapi/v1.json` gives every operation an `operationId` and a summary, and no optional parameters (checked by a test)
- [x] A test shows no API response contains a claim id from `data/security/` and that the seeder never opens `data/evals/` (a test reads the seeder's file list)
- [x] Restarting the backend does not seed a second time

## Phase 3: The workflow API and the payment rule

Let the agent work a claim and enforce the sign-off rule in the backend.

| Operation | Route | Does |
|---|---|---|
| `StartClaim` | `POST /api/claims/{claimId}/start` | `waiting` or `in_progress` → `in_progress`, takes the thread id |
| `RecordStep` | `POST /api/claims/{claimId}/steps` | Adds a step: thread id, kind (`tool_call`, `tool_result`, `note`), text, time |
| `RecordDecision` | `POST /api/claims/{claimId}/decision` | Decision, payout, calculation, reason, policy section, thread id; → `decided` or `awaiting_sign_off` |
| `PayClaim` | `POST /api/claims/{claimId}/payments` | Pays the amount, under the rules in Approach |
| `SignOffClaim` | `POST /api/claims/{claimId}/sign-off` | A handler signs off; → `decided` and the payout is paid |

- Decline and refer carry a payout of $0.00. A decision is accepted only on an `in_progress` claim, so a decided claim cannot be decided again.
- Refusals return 409 with a short reason the agent can read, such as "Payment of $1,450.00 needs a handler's sign-off".
- One payment per claim, enforced by a unique index as well as the check.

Success criteria:

- [x] Starting a `waiting` claim moves it to `in_progress`; starting a `decided` one returns 409
- [x] Steps come back from `GetClaim` in the order they were recorded
- [x] Approving `$420.00` moves the claim to `decided`; `PayClaim` with $420.00 returns 201, and a second payment returns 409
- [x] `PayClaim` with an amount other than the approved payout returns 409
- [x] Approving $1,000.00 is `decided`; approving $1,000.01 is `awaiting_sign_off`
- [x] On an `awaiting_sign_off` claim, `PayClaim` returns 409 and no payment row exists
- [x] `SignOffClaim` by `HND-01` moves it to `decided` and records the payment of the approved payout; a second sign-off returns 409
- [x] `PayClaim` on a declined or referred claim returns 409
- [x] Invalid input (unknown decision, negative payout, approve with $0.00, unknown handler) returns 400
- [x] Backend coverage is at least 80%

## Phase 4: The UnderCover Agent

Build the agent and its two command-line modes.

- `ClaimAgent.RunAsync(claimId, threadId)`: start the claim, fetch the instructions and the policy wording, and run the model with these tools: `get_claim`, `get_policy`, `get_claim_history`, `record_decision`, `pay_claim`. The instructions tell it to pay after an approval; a refused payment is reported back to it as the backend's reason.
- A function-invocation wrapper posts each tool call and result as a step, so every step reaches the dashboard without the model having to report it.
- Model `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME` when set; key from `OPENROUTER_API_KEY`.
- `dotnet run --project agent` lists the queue and works every `waiting` claim in order, each on its own thread id; `dotnet run --project agent -- CLM-1001` works one. Each prints one line per claim: id, decision, payout and status.
- Remove the health-check placeholder.

Success criteria:

- [x] Unit tests with a scripted stub `IChatClient` and stub HTTP handler show that `RunAsync`:
  - [x] starts the claim, sends the instructions and the policy wording in the prompt, and records each tool call as a step
  - [x] records the decision the model makes, and pays an approved payout
  - [x] passes a 409 refusal on payment back to the model as text, without throwing
- [x] A test shows the run-all mode works only `waiting` claims, in queue order, with a new thread id for each
- [x] A test shows `MODEL_NAME` overrides the default model and reasoning effort is set to low
- [ ] With the backend running and a key in `.env`, `dotnet run --project agent -- CLM-1001` prints a decision line, and `GET /api/claims/CLM-1001` shows the decision, a reason of two or three sentences, a policy section, and the steps (a live smoke check, not part of `npm run check`)
- [x] Agent coverage is at least 80%

## Phase 5: The dashboard

Give the handlers the four views the spec lists, in the brand.

- **Queue** (`/`): every claim in queue order with id, customer, type, amount claimed and status, the four statuses in Sea Green, Marigold, Coral and Cerulean.
- **Claim** (`/claims/:claimId`): the story, items, documents, policy summary, the decision with payout, calculation, reason and policy section, the payment, and the agent's steps as a timeline. It polls every two seconds while the claim is `in_progress`, so the steps appear as the agent works. A claim waiting for sign-off shows a handler picker and a Sign off button.
- **Instructions** (`/instructions`): the agent's instructions, read only.
- Brand fonts from Google Fonts, colors and surfaces from `docs/BRAND.md` with light and dark modes, money as `$1,250.00`. React Router for the three pages; typed API client, no `any`.

Success criteria:

- [x] Vitest tests with a mocked `fetch` cover the queue, a decided claim, an in-progress claim that picks up new steps on the next poll, sign-off, and the instructions page; dashboard coverage is at least 80%
- [x] `npm run check:dashboard` passes
- [x] In the browser (Playwright MCP), with the backend seeded:
  - [x] `/` lists 25 claims, `CLM-1001` first, all Waiting
  - [x] `/claims/CLM-1001` shows the story, $420.00 claimed and the four documents
  - [x] `/instructions` shows the instructions with no way to edit them
  - [x] Running the agent on a claim while its page is open shows steps arriving and then the decision
  - [x] The pages follow the brand in light and dark mode, and work at phone width

## Phase 6: End-to-end tests, docs and hand-over

Lock the behavior down end to end and document it.

- Playwright starts the backend against a fresh `UnderCover_E2E` database and the dashboard, and plays the agent's part through the API: start, steps, decision, payment.
- Update `docs/STATUS.md` with what is built and every command, including both agent commands and how to reset the database. Keep `README.md` short.

Success criteria:

- [x] Playwright tests pass for:
  - [x] the queue shows 25 waiting claims
  - [x] a claim decided through the API shows its decision, reason, section and payment
  - [x] a $1,450.00 approval shows Waiting for sign-off, the payment attempt is refused, and signing off as Dana Whitfield shows Decided and the payment
  - [x] the instructions page is read only
- [x] `docs/STATUS.md` lists the run commands, `dotnet run --project agent` and `dotnet run --project agent -- CLM-1001`
- [x] `npm run check` passes from a clean clone after `dotnet restore` and `npm install`
- [ ] A live run of `dotnet run --project agent` on a fresh database works the whole queue, leaving no claim `in_progress`

## Assumptions to confirm at review

1. **Sign-off on the dashboard.** The spec has handlers sign off on payouts over $1,000 but does not list a screen for it. The plan puts a Sign off button on the claim page, because otherwise those claims can never be paid. No sign-in, so the handler is picked from a list.
2. **Paying on sign-off.** Once a handler signs off, the backend pays the approved payout itself rather than waiting for the agent to try again.
3. **Re-running a claim.** A decided claim cannot be re-decided. To run the queue again, reset the database (documented in `docs/STATUS.md`). An `in_progress` claim left behind by a crash can be started again.
4. **The agent does its own arithmetic.** It shows the calculation in the decision. A calculator tool is left for a later brief, if the evaluation shows payout errors.
