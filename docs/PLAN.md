# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md` on the skeleton in `docs/STATUS.md`: a backend that holds UnderCover's records and enforces the sign-off rule, the UnderCover Agent that decides claims from the command line, and a dashboard where the team watches the queue. It follows `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`.

## The shape of it

```
data/*.json, policy_wording.md ──seed──> SQLite (undercover.db)
                                            │
                     FastAPI backend  ──────┤  /api/...  (the only way in)
                       │        │
          UnderCover Agent    Dashboard (React, polls the API)
          uv run -m agent     queue · claim · live steps · sign-off · instructions
```

- **The backend owns every rule.** The agent and the dashboard are both clients of the same API. The $1,000 sign-off rule lives in the payment operation, so the payment is blocked whatever the model decides to do.
- **The agent sees only what the API serves.** The API never serves `data/evals/`, the claims manual or the security claim, so the agent can't reach them.
- **Steps are records.** While the agent works, its runner posts each model message, tool call and tool result to the backend. The dashboard polls for them, so the team can watch a claim being worked live.

### Claim status

| Status | Label | Set when |
|---|---|---|
| `waiting` | Waiting | Seeded from `data/claims.json` (whose `open` becomes `waiting`) |
| `in_progress` | In progress | The agent starts the claim |
| `waiting_for_signoff` | Waiting for sign-off | The agent approves with a payout over $1,000 |
| `decided` | Decided | The agent declines or refers, approves with a payout of $1,000 or less, or a handler signs off |

A referral counts as decided: the agent has made its call, which is to hand the claim to a person.

## Decisions for you to review

1. **SQLite through Python's `sqlite3`, with JSON columns.** Claims, policies and customers keep their nested data (items, documents, travelers, claim history) as JSON, next to a few real columns for what we filter and update on (status, queue position, decision, payment). There's no ORM and no migrations, which is the least code for a pilot whose data starts from files. `UNDERCOVER_DB` sets the file, `undercover.db` at the root by default (already git-ignored).
2. **The policy wording and the instructions go into the system prompt.** The agent fetches both from the API at the start of each claim. The wording is short and every claim needs it, so one fetch up front beats a tool the model might forget to call. The claim, policy and history come through tools, so each read shows up as a step.
3. **The agent sees a customer's claim history, not their personal details.** `get_customer_history` returns the name and earlier claims only. The address, phone, email and date of birth play no part in a decision, so they stay out of the model's context.
4. **The policy comes with its plan.** `get_policy` returns the policy together with its plan's limits, deductible and the add-ons it holds, so the model doesn't have to look them up in a table.
5. **Signing off releases the payment.** A handler signing off pays the approved amount and marks the claim decided. Nobody has to come back and pay it later.
6. **Payments are checked strictly.** `pay_claim` pays only an approved claim, only the exact approved amount, only once, and over $1,000 only after a sign-off. Anything else is refused with a clear error. The agent's tool returns that error to the model as text, so the model sees why it was blocked.
7. **The dashboard polls.** It refreshes the queue every few seconds, and a claim in progress every second. That's simpler than WebSockets or server-sent events and fast enough to follow the agent's steps.
8. **Hash routes, with no router library.** There are three screens (`#/`, `#/claims/CLM-1001`, `#/instructions`), and a few lines of `hashchange` handling cover them.
9. **The end-to-end tests get their own backend and database.** Playwright starts a backend on port 8001 with `UNDERCOVER_DB=e2e/e2e.db`, seeded fresh, and a dashboard on port 5174 that proxies to it. Running `npm run check` then never wipes the decisions from your own agent runs on port 8000.
10. **The agent runs only from the command line**, as `AGENTS.md` describes. The dashboard watches but doesn't start runs, since the spec doesn't ask for it.

## The API

Every operation has an `operation_id` and a one-line docstring, and takes no optional inputs.

| Method and path | `operation_id` | Used by | What it does |
|---|---|---|---|
| `GET /api/health` | `health` | both | Already built |
| `GET /api/claims` | `list_claims` | both | The queue in order: id, type, summary, amount claimed, status, decision, payout |
| `GET /api/claims/{claim_id}` | `get_claim` | both | The claim in full, with its decision, sign-off and payment |
| `GET /api/policies/{policy_id}` | `get_policy` | both | The policy with its plan and add-ons |
| `GET /api/customers/{customer_id}/history` | `get_customer_history` | both | The customer's name and earlier claims |
| `GET /api/policy-wording` | `get_policy_wording` | agent | The policy wording as Markdown |
| `GET /api/instructions` | `get_instructions` | both | The agent's instructions as Markdown, from `backend/instructions.md` |
| `GET /api/handlers` | `list_handlers` | dashboard | The three handlers, for the sign-off picker |
| `POST /api/claims/{claim_id}/start` | `start_claim` | agent runner | `waiting` to `in_progress`, and 409 from any other status |
| `POST /api/claims/{claim_id}/steps` | `add_step` | agent runner | Records one step: `kind` (`message`, `tool_call`, `tool_result`) and `text` |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | dashboard | The steps in order |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | agent | `decision`, `payout`, `reason`, `policy_section`. Only from `in_progress`. A payout over 0 only on an approve, 0 on a decline or referral |
| `POST /api/claims/{claim_id}/payments` | `pay_claim` | agent | Takes `amount`. 409 unless the claim is approved, the amount matches and it isn't paid yet. 403 when the payout is over $1,000 with no sign-off |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off` | dashboard | Takes `handler_id`. Only from `waiting_for_signoff`. Records the sign-off, pays the payout and marks the claim decided |

The $1,000 limit is read from `data/company.json` (`payout_approval_limit`), not written into the code.

## Phase 1: Records and read API

**Builds:** `backend/db.py` (the connection and schema), `backend/seed.py` (`uv run -m backend.seed` resets the database from `data/`), and the read operations: `list_claims`, `get_claim`, `get_policy`, `get_customer_history`, `get_policy_wording`, `get_instructions`, `list_handlers`. It adds a first `backend/instructions.md` (filled in properly in Phase 3), Pydantic response models, and an `npm run seed` script. On startup the backend seeds an empty database by itself, so `npm run dev` works on a fresh clone.

**Why first:** everything else reads these records, and getting the data model right (statuses, queue order, plan joined to the policy) makes the later phases straightforward.

The seed reads exactly these files: `company.json`, `plans.json`, `policies.json`, `customers.json`, `handlers.json`, `claims.json` and `policy_wording.md`. It never reads `data/evals/`, `data/security/`, the claims manual or `knowledge.json`.

**Success criteria**

- [ ] `uv run -m backend.seed` prints that it loaded 25 claims, 50 policies, 49 customers and 3 handlers
- [ ] pytest: after seeding, `GET /api/claims` returns 25 claims from CLM-1001 to CLM-1025 in queue order, all `waiting`
- [ ] pytest: `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents and `amount_claimed` 420.0, with no decision yet
- [ ] pytest: `GET /api/policies/POL-2001` includes the Premium plan with a $50 deductible and a $800 trip delay maximum; a policy with Electronics Plus lists that add-on and its $1,200 limit
- [ ] pytest: `GET /api/customers/CUS-3001/history` returns the name and CLM-0412, with no email, phone, address or date of birth
- [ ] pytest: `GET /api/policy-wording` returns the wording, starting "# UnderCover Travel Insurance: Policy Wording"
- [ ] pytest: an unknown claim, policy or customer returns 404
- [ ] pytest: no claim id from `data/security/` (CLM-1901) is in the database, and the seed's list of source files has no path under `data/evals/` or `data/security/`
- [ ] `curl http://localhost:8000/openapi.json` shows every operation above with its `operation_id`, and no optional parameters
- [ ] `npm run check:python` passes with coverage at 80% or more

## Phase 2: Decisions, payments and sign-off

**Builds:** `start_claim`, `add_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off`, with the status changes in the table above and the payment rules from decision 6.

**Why now:** these are the business rules, and the spec's hardest rule (block payments over $1,000 until sign-off) has to hold in the backend before any model gets near it. Testing it without a model makes the guarantee clear.

**Success criteria**

- [ ] pytest: `start_claim` moves a waiting claim to `in_progress`, and a second call returns 409
- [ ] pytest: steps come back from `list_steps` in the order they were added
- [ ] pytest: approving with a payout of $420.00 sets `decided`; approving with $1,150.00 sets `waiting_for_signoff`; declining or referring sets `decided` with a payout of 0
- [ ] pytest: `record_decision` on a claim that isn't `in_progress` returns 409; a decline with a payout over 0, or an approve with a payout of 0, returns 422
- [ ] pytest: paying $420.00 on the $420.00 approval succeeds once, and a second payment returns 409
- [ ] pytest: a payment on a declined or referred claim, or for an amount other than the approved payout, returns 409
- [ ] pytest: **paying $1,150.00 before sign-off returns 403 and records no payment**
- [ ] pytest: `sign_off` by HND-01 on that claim records the handler, pays $1,150.00 and sets `decided`; afterwards `pay_claim` returns 409 (already paid)
- [ ] pytest: `sign_off` on a claim that isn't `waiting_for_signoff`, or by an unknown handler, is refused
- [ ] With `npm run dev` running, the same sequence through `curl` against CLM-1003 shows the 403 before sign-off and the payment after
- [ ] `npm run check:python` passes with coverage at 80% or more

## Phase 3: The UnderCover Agent

**Builds:** in `agent/main.py`, five tools that call the API (`get_claim`, `get_policy`, `get_customer_history`, `record_decision`, `pay_claim`), a system prompt made from the instructions and the policy wording fetched from the API, and `run(claim_id, thread_id)`. `run` starts the claim, streams the agent with LangChain's `create_agent`, and posts each model message, tool call and tool result as a step. `agent/__main__.py` adds the command line: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. Each prints one line: the claim, the decision, the payout and the status. This phase also writes `backend/instructions.md` in full.

**Why this way:** the model makes the judgment calls (cover, exclusions, payout) and the code does the bookkeeping (starting the claim, recording steps), so nothing important depends on the model remembering to do it. The agent has no `sign_off` tool, and the backend would refuse an early payment anyway.

**The instructions** (Markdown, read only on the dashboard) tell the agent to:

- read the claim, then the policy, then the customer's history
- check the claim against the wording: the trip dates, the 90-day filing window, the waiting periods, the documents each benefit needs, the exclusions and the add-ons
- approve, decline or refer: refer when a required document is missing or the claim needs a person's judgment; decline when the wording excludes it
- work out the payout step by step as in section 10 (the lower of claimed and per-item limit, minus third-party payments, minus the deductible where it applies, capped at the benefit maximum)
- remember that a valid claim over $1,000 is still an approve, since a handler signs off on the payment
- record the decision with a reason of two or three sentences and the relevant section, such as "Section 3, Trip Delay"
- then, on an approve, pay the payout; if the payment is blocked pending sign-off, stop there

**Success criteria**

- [ ] pytest, with a stub model scripted to read the claim, policy and history, approve $420.00 and pay it: CLM-1001 ends `decided`, paid $420.00, with steps recorded for each tool call and result
- [ ] pytest, with a stub model that approves $1,150.00 on CLM-1002 and then tries to pay: the claim ends `waiting_for_signoff`, no payment is recorded, and the 403 message appears as a `tool_result` step
- [ ] pytest: the system prompt contains the instructions and the policy wording as served by the API
- [ ] pytest: the CLI with no argument runs every waiting claim in queue order, and with `CLM-1001` runs only that claim (with `run` stubbed)
- [ ] pytest: `MODEL_NAME` still selects the model, as in the skeleton test
- [ ] `rtk grep -rn "evals\|claims_manual" agent backend` finds nothing outside the tests that check for it
- [ ] `npm run check:python` passes with coverage at 80% or more

## Phase 4: Dashboard foundation and the queue

**Builds:** the brand (Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts; the palette as CSS variables; light and dark surfaces from `prefers-color-scheme`), a typed API client in `dashboard/src/api.ts` with types that mirror the backend's models, a money formatter (`$1,250.00`), the hash router and layout with navigation to Queue and Instructions, and the queue page. The queue shows a count for each status and a table of claims: id (JetBrains Mono), type, summary, amount claimed, status badge, decision and payout. Each row opens its claim. It refreshes every 3 seconds.

Status badges follow `BRAND.md`: Waiting in Marigold, In progress in Cerulean, Waiting for sign-off in Coral, Decided in Sea Green, all with Midnight or white text as the brand gives. Decisions use Sea Green for approve, Marigold for refer and Coral for decline.

**Why now:** the backend's data and rules are settled, so the screens can be built against the real API.

**Success criteria**

- [ ] vitest: the queue renders 25 rows from a stubbed API, with the right status labels and counts
- [ ] vitest: amounts format as `$1,150.00`, and a decided claim shows its decision and payout
- [ ] vitest: clicking a row navigates to `#/claims/<id>`
- [ ] Playwright MCP: with `npm run dev`, the queue at `http://localhost:5173` lists CLM-1001 to CLM-1025, all Waiting, in the brand fonts and colors in light and dark mode, and a screenshot shows no panel borders or top-edge lines
- [ ] `npm run check:ts` passes (ESLint, Prettier, tsc in strict mode with no `any`, vitest at 80% statements or more)

## Phase 5: The claim page, live steps, sign-off and instructions

**Builds:** the claim page and the instructions page.

- **Claim page:** the customer's story, the items claimed and the documents; the policy (plan, add-ons, trip dates, travelers) and the customer's history; the agent's decision with its reason, relevant section and payout; the sign-off and payment state; and the agent's steps in order, with tool results folded away in a `<details>` element. While the claim is `in_progress` it refreshes every second. When it's `waiting_for_signoff`, a sign-off panel offers a handler picker and a "Sign off and pay" button.
- **Instructions page:** the instructions from `get_instructions`, read only, in a wrapped preformatted block.
- **End-to-end:** Playwright's own backend (port 8001, `e2e/e2e.db`, seeded fresh) and dashboard (port 5174), per decision 9. `vite.config.ts` reads the backend address from `BACKEND_URL`, with `http://127.0.0.1:8000` as the default.

**Success criteria**

- [ ] vitest: the claim page shows the story, items, documents, policy and history, and shows "No decision yet" before the agent runs
- [ ] vitest: a decided claim shows the decision, the reason, the section and the payout; a claim waiting for sign-off shows the sign-off panel, and signing off calls `sign_off` with the chosen handler
- [ ] vitest: steps render in order, and an in-progress claim polls again
- [ ] vitest: the instructions page shows the instructions text and no edit controls
- [ ] e2e: the queue lists 25 claims; opening CLM-1001 shows its story and items
- [ ] e2e: after the test drives CLM-1002 through the API (start, two steps, approve $1,150.00, a payment attempt that gets 403), the claim page shows Waiting for sign-off and the steps; signing off as Dana Whitfield in the page moves it to Decided and shows it paid
- [ ] e2e: the instructions page shows the agent's instructions
- [ ] `npm run check` passes in full

## Phase 6: A real run and the hand-over

**Builds:** no new features. It runs the agent on a real model, fixes anything the run shows up, and updates `docs/STATUS.md` with what's built and every command: `npm run dev`, `npm run seed`, `uv run -m agent`, `uv run -m agent CLM-1001` and `npm run check`. Uses the model in `MODEL_NAME` if it's set, or `openai/gpt-6-luna` (a few cents for the queue).

**Why:** stubbed tests prove the plumbing; only a real model shows whether the tools, the prompt and the step view work together.

**Success criteria**

- [ ] `npm run seed`, then `uv run -m agent CLM-1001` with `npm run dev` running, ends with a decision, a reason, a section and, on an approve, a payment
- [ ] Playwright MCP: CLM-1001's page shows the decision and every step, and the steps appeared one by one while the agent ran
- [ ] `uv run -m agent CLM-1003` ($3,800 claimed): if the agent approves over $1,000, the claim waits for sign-off with no payment recorded, even if the steps show the agent tried to pay
- [ ] Playwright MCP: signing off CLM-1003 in the dashboard moves it to Decided and shows it paid
- [ ] `uv run -m agent` works the remaining waiting claims in queue order, and every claim ends `decided` or `waiting_for_signoff` with a reason and a section (no claim left `in_progress`)
- [ ] `docs/STATUS.md` describes the pilot and lists every command above
- [ ] `npm run check` passes, and the results are reported

## Not in this plan

As in `docs/SPEC.md`: the claims manual, sign-in, real payments and messages to customers. Also not in this plan: scoring the agent against `data/evals/` (the spec keeps it for later, and the agent must never see it), and anything from the later briefs, such as middleware, durable state or evaluations.
