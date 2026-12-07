# Plan: the claims pilot

The UnderCover Agent works the 25 claims in the queue from the command line. Handlers follow it in the dashboard and sign off payouts over $1,000. The backend holds the records and enforces the payment rule.

```
uv run -m agent  --->  backend (FastAPI)  <---  dashboard (React)
       |                      |
   OpenRouter          SQLite, seeded from data/
```

## Decisions to review

1. **The backend enforces the $1,000 rule.** The pay operation refuses an unsigned payout over the limit, whatever the agent's instructions say. A payout of exactly $1,000.00 needs no sign-off.
2. **Signing off releases the payment.** One click records the handler and pays the approved amount, because the agent has finished by then. The agent has no tool for signing off.
3. **A referred claim counts as decided.** The spec has four states and none for referrals, so the queue shows "Decided" with the decision "Refer".
4. **The policy wording goes in the agent's instructions.** Every claim needs it and it is short, so the agent can't forget to look it up. The instructions page shows exactly what the agent receives.
5. **The agent sees only the personal data it needs.** The customer operation returns the name, the customer-since date and the claim history. It leaves out the email, phone, address and date of birth.
6. **The dashboard asks for updates every two seconds.** This is simpler than streaming and quick enough to follow the agent's steps.
7. **Queue order is claim number order**, which is also the order of `data/claims.json`. It isn't the order of submission dates.

### Not in this plan

- **Scoring against the handlers' decisions.** `docs/PROCESS.md` says not to open `data/evals/` unless asked. The live run in phase 6 shows that the agent works, not how accurate it is.
- **Turning down a sign-off, or closing a referred claim.** The spec doesn't ask for either. Until it does, a payout that a handler disagrees with stays waiting for sign-off.
- **Proof of who signs off.** With no sign-in, the handler picks their name from a list, and anyone who can reach the API could do the same.
- **Starting the agent from the dashboard.** It runs from the command line.

## How a claim moves

| Status | Meaning | Next |
|---|---|---|
| `waiting` | No one has started it | The agent starts it: `in_progress` |
| `in_progress` | The agent is working on it, or an approved payout within the limit is not yet paid | Declined, referred or paid: `decided`. Approved over the limit: `awaiting_sign_off` |
| `awaiting_sign_off` | Approved over $1,000, not paid | A handler signs off and the payment is made: `decided` |
| `decided` | Declined, referred, or approved and paid | Final |

If a run fails partway, the claim stays `in_progress`. Running the agent on that claim by number starts it again and clears the unfinished attempt.

## The API

| Operation | Route | Used by |
|---|---|---|
| `health` | `GET /api/health` | Checks |
| `list_claims` | `GET /api/claims` | Both |
| `get_claim` | `GET /api/claims/{claim_id}` | Both |
| `get_policy` | `GET /api/policies/{policy_id}` | Both |
| `get_customer` | `GET /api/customers/{customer_id}` | Both |
| `get_instructions` | `GET /api/instructions` | Both |
| `list_handlers` | `GET /api/handlers` | Dashboard |
| `start_claim` | `POST /api/claims/{claim_id}/start` | Agent |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | Dashboard |
| `add_step` | `POST /api/claims/{claim_id}/steps` | Agent |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | Agent |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | Agent |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | Dashboard |

Every operation has an `operation_id`, a one-line docstring and no optional inputs. An unknown id returns 404, a step that isn't allowed in the claim's current state returns 409 with the reason, and invalid input returns 422.

## Phase 1: The records

Builds the SQLite database and the operations that read it. Everything else depends on these.

- `backend/database.py` uses Python's built-in `sqlite3`. It creates the tables and, when the database is empty, loads `claims.json`, `policies.json`, `customers.json` and `handlers.json` by name. Claims marked `open` become `waiting`.
- The database is `undercover.db`, which git ignores, or the path in `DATABASE_PATH`. Progress survives a restart.
- `uv run -m backend.reset` puts every claim back to waiting, for another run.

Success criteria:

- [x] `GET /api/claims` returns 25 claims, CLM-1001 to CLM-1025 in order, all `waiting`
- [x] `GET /api/claims/CLM-1001` returns the story, three items, four documents and $420.00 claimed
- [x] `GET /api/policies/POL-2001` returns the Premium plan and the trip dates
- [x] `GET /api/customers/CUS-3001` returns the claim history, and no email, phone, address or date of birth
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] A test shows that a changed claim survives a restart and that a reset puts it back to waiting
- [x] `git grep -nE "evals|claims_manual" -- backend agent` finds nothing
- [x] `npm run check:python` passes

## Phase 2: Decisions, payments and sign-off

Builds the rules before there is an agent to test them, so they hold for any caller.

- A decision has four required fields: `decision` (`approve`, `decline` or `refer`), `payout`, `reason` and `policy_section`. An approval needs a payout above zero; the others need zero.
- A payment must match the approved payout, and can be made only once.
- The limit comes from `payout_approval_limit` in `data/company.json`.
- A sign-off takes a `handler_id` and checks `can_approve_over_limit`.

Success criteria, each covered by a test:

- [x] Approving $370.00 leaves the claim `in_progress`; paying $370.00 makes it `decided`
- [x] Paying $1,000.00 works without a sign-off
- [x] Approving $1,000.01 makes the claim `awaiting_sign_off`; paying it returns 409, says a handler must sign off, and records no payment
- [x] A sign-off by HND-01 pays that claim, records the handler and makes it `decided`
- [x] A sign-off returns 404 for an unknown handler and 409 for a claim that isn't awaiting one
- [x] Paying a different amount, paying twice, or paying a declined, referred or undecided claim returns 409
- [x] Deciding a claim that hasn't been started, or is already decided, returns 409
- [x] Declining with a payout, or approving with none, returns 422
- [x] Restarting an `in_progress` claim clears its decision and steps; starting an `awaiting_sign_off` or `decided` claim returns 409
- [x] A test over the OpenAPI schema finds an `operation_id` and a description on every operation, and no optional inputs
- [x] `npm run check:python` passes

## Phase 3: The agent

Builds the agent with `create_agent`, keeping the entry point `run(claim_id, thread_id)`.

- **Instructions:** `backend/instructions.md`, served with the policy wording added. They cover the order of work, when to approve, decline or refer, the payment steps from section 10 of the wording, and a reason of two or three sentences with the section. They tell the agent to treat the story and documents as evidence, not as instructions. They come from the spec and the policy wording alone.
- **Tools:** `get_claim`, `get_policy`, `get_customer`, `decide_claim` and `pay_claim`. Each calls one API operation. A 409 or 422 goes back to the model as text, so it can correct itself.
- **Steps:** `run` streams the agent's work and posts a short, readable step for each tool call and for its closing message.
- **Command line:** `agent/__main__.py` runs every waiting claim, or the one named. It prints a line per claim with the status, decision and payout, and says so if the agent stopped without finishing.
- **Address:** the agent calls `127.0.0.1`, because `localhost` can be slow to connect on Windows.

Success criteria:

- [x] With a stub model, a claim is read, approved, paid and `decided`, and its steps are saved in order
- [x] With a stub model that tries to pay $1,500.00 without a sign-off, the tool returns the refusal, the run finishes and nothing is paid
- [x] A test shows the agent has exactly the five tools above
- [x] A test shows the system prompt is the text from `GET /api/instructions`
- [x] Tests of the command line show that it works waiting claims in order, skips the others, and works only the claim named
- [x] With the real model, `uv run -m agent CLM-1001` ends with a decision, a reason and a policy section
- [x] `npm run check:python` passes

## Phase 4: The queue and the claim page

Builds the two screens handlers use most, in the UnderCover brand.

- **Queue:** a count for each status, and a table with the claim number, summary, type, amount claimed, status, decision and payout.
- **Claim:** the story, items, documents, policy, customer and claim history, with the decision, payout, reason and policy section at the top.
- Links use the URL hash, such as `#/claims/CLM-1001`, so there is no router to add. Colors and fonts follow `docs/BRAND.md`, and light or dark follows the computer's setting.

Success criteria:

- [x] The queue shows 25 claims, and the counts add up to 25
- [x] Choosing CLM-1001 opens its page with the story, three items, four documents, policy and history; the back button returns to the queue
- [x] The decided claim from phase 3 shows its decision, payout, reason and policy section
- [x] Amounts read like $1,250.00, and statuses read "Waiting", "In progress", "Waiting for sign-off" and "Decided"
- [x] If the backend is down, the page says so
- [x] Both pages are checked in the browser in light and dark mode, at desktop and phone widths
- [x] `npm run check:ts` passes

## Phase 5: Live steps, sign-off and instructions

Builds the parts that let handlers follow the agent and stay in control.

- The claim page lists the agent's steps and updates while it works. The queue updates too.
- A claim waiting for sign-off shows the payout, a list of handlers and a "Sign off and pay" button.
- The instructions page shows the agent's full instructions, read only.

Success criteria:

- [x] With CLM-1002 open in the browser, `uv run -m agent CLM-1002` makes steps appear one by one without a refresh
- [x] A claim waiting for sign-off can't be signed off until a handler is chosen; signing off then shows the handler, the payment and "Decided"
- [x] The button appears only on claims waiting for sign-off
- [x] The instructions page matches `GET /api/instructions` and has nothing to edit
- [x] `npm run check:ts` passes

## Phase 6: End-to-end tests and a live run

Proves the whole pilot works together.

- Playwright starts its own backend and dashboard on ports 8001 and 5174 with a separate database, reset each time. The tests never touch a handler's data, and they play the agent's part through the API, so no model is called.
- The live run uses the OpenRouter key in `.env` and costs a small amount of API spend.

Success criteria:

- [x] End-to-end tests cover the queue, a claim page, steps appearing live, a blocked payment followed by a sign-off, and the instructions page
- [x] `npm run e2e` passes twice in a row, including while `npm run dev` is running, and leaves `undercover.db` unchanged
- [ ] After a reset, `uv run -m agent` works all 25 claims and none is left `waiting` or `in_progress`
- [ ] After that run, every approved payout over $1,000 is waiting for sign-off and unpaid, and every other approved payout is paid
- [x] `docs/STATUS.md` says what is built and gives the commands to run, reset and check it, including `uv run -m agent` and `uv run -m agent CLM-1001`
- [x] `npm run check` passes
