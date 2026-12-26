# Plan: the claims pilot

The pilot has three parts: a backend that holds the claims and enforces the rules, an agent that works the queue through the backend's API, and a dashboard where handlers watch the work and sign off large payouts. It starts from the hello-world skeleton and is built in six phases.

## How it fits together

```
uv run -m agent  --->  backend (FastAPI, SQLite)  <---  dashboard (React)
 decides claims         records, rules, payments        polls for changes, signs off
```

The agent and the dashboard never talk to each other. The agent posts each step it takes to the backend, and the dashboard reads the steps from there.

## Design choices to review

1. **The backend enforces the $1,000 rule, not the prompt.** `pay_claim` refuses any payout over the limit, every time. The only operation that can pay one is `sign_off`, which needs a handler and isn't among the agent's tools. The limit comes from `data/company.json`.
2. **The agent can only touch the claim it's working on.** Its tools take no claim id: the entry point fixes it for the run. A mistake, or a customer's story that names another claim, can't lead it to read, decide or pay a different one.
3. **The policy wording goes in the agent's instructions, not behind a tool.** It's about 8 KB, so it fits easily, and the agent can't forget to read it. The backend returns the instructions and the wording as one text, so the Instructions page shows exactly what the agent is given. We use the full wording, `policy_wording.md`, because it's the contract. The short version isn't used.
4. **Contact details stay in the backend.** The API returns a customer's name and claim history, and leaves out the email, phone, address and date of birth. Neither the agent nor the screens need them, so they never reach the model provider.
5. **An unfinished claim goes back to the queue.** If a run fails, or ends without a decision or a payment that was due, the claim returns to waiting. A claim that shows as decided is therefore always finished.
6. **The dashboard polls every two seconds.** Streaming would be more to build and test, and nobody would notice the difference at this scale.
7. **Three small packages for the dashboard:** `react-router` for a link to each claim, and `react-markdown` with `remark-gfm` so the instructions and the plan table read as a document. Styling is plain CSS.

## Claim states

| State | Shown as | How a claim gets there |
|---|---|---|
| `waiting` | Waiting | Seeded, or released after an unfinished run |
| `in_progress` | In progress | `start_claim` |
| `awaiting_sign_off` | Waiting for sign-off | Approved with a payout over $1,000 |
| `decided` | Decided | Declined, referred, or approved and paid |

An approval of $1,000 or less stays in progress until the agent pays it. A decision can't be changed once recorded, and a decided claim can't be started again. To run the queue again, reseed it.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. A request that breaks a rule gets a 409 with a plain sentence saying why, which the agent reads as the result of its tool call.

| Operation | Route | Agent tool |
|---|---|---|
| `health` | `GET /api/health` | |
| `list_claims` | `GET /api/claims` | |
| `get_claim` | `GET /api/claims/{claim_id}` | Yes |
| `get_policy` | `GET /api/claims/{claim_id}/policy` | Yes |
| `get_claim_history` | `GET /api/claims/{claim_id}/history` | Yes |
| `get_instructions` | `GET /api/instructions` | |
| `list_handlers` | `GET /api/handlers` | |
| `start_claim` | `POST /api/claims/{claim_id}/start` | |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | |
| `add_step` | `POST /api/claims/{claim_id}/steps` with `title`, `detail` | |
| `record_decision` | `POST /api/claims/{claim_id}/decision` with `decision`, `payout`, `section`, `reason` | Yes |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` with `amount` | Yes |
| `sign_off` | `POST /api/claims/{claim_id}/sign-off` with `handler_id` | |
| `release_claim` | `POST /api/claims/{claim_id}/release` | |

---

## Phase 1: The records and the queue

Load UnderCover's records into SQLite and serve them. This comes first because the agent and the dashboard both read from it.

- `backend/db.py`: the tables and the connection, using Python's built-in `sqlite3`. The database is `backend/undercover.db`, which git ignores, or the path in `UNDERCOVER_DB` for tests.
- `backend/seed.py`: `uv run -m backend.seed` clears the database and loads the claims, policies, customers, plans and handlers. It names each file it loads, and none are in `data/evals/`. The backend also seeds on startup when there's no database, so `npm run dev` works the first time.
- `backend/models.py` and the read operations: `list_claims`, `get_claim`, `get_policy` (with the plan's limits and the add-ons' effects), `get_claim_history` and `list_handlers`.

Success criteria:

- [x] `npm install` completes and `npm run check` passes on the untouched skeleton, so any later failure is ours
- [x] `uv run -m backend.seed` reports 25 claims
- [x] `GET /api/claims` returns CLM-1001 to CLM-1025 in queue order, all `waiting`
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items totaling $420.00 and 4 documents, and an unknown claim id returns 404
- [x] `GET /api/claims/CLM-1001/policy` returns the Premium plan with a 6-hour trip delay waiting period and an $800.00 maximum
- [x] A test confirms that no response contains a customer's email, phone, address or date of birth. One exception, outside our control: a customer can put their own address in the evidence they send, as in CLM-1008
- [x] A test reads the OpenAPI schema and confirms that every operation has an `operation_id`, a one-line description and no optional inputs
- [x] `grep -rn "evals" backend agent --include="*.py"` finds nothing
- [x] `npm run check:python` passes

## Phase 2: Decisions, payments and sign-off

Add the operations that change a claim, with the rules inside them. They're built and tested before the agent exists, so the $1,000 rule never depends on how a model behaves.

- `backend/claims.py`: `start_claim`, `add_step`, `list_steps`, `record_decision`, `pay_claim`, `sign_off` and `release_claim`, each moving a claim between the states above in one transaction.
- `record_decision` takes a payout above zero for an approval and exactly zero for a decline or a referral.
- `pay_claim` needs an approval, an amount equal to the recorded payout, and a payout within the limit. The payments table allows one payment per claim, so the database itself rules out paying twice.
- `sign_off` records the handler and the time, pays the claim in full and marks it decided. It accepts only handlers whose record says they can approve over the limit.
- `release_claim` returns an in-progress claim to waiting and clears any unpaid decision. The steps stay visible until the next start.

Success criteria, each covered by a test:

- [x] Approving $1,000.00 and paying it works, and the claim is decided
- [x] Approving $1,000.01 leaves the claim waiting for sign-off, `pay_claim` returns 409 and no payment is recorded
- [x] Paying $1,000.00 against an approved $1,200.00 returns 409, so a large payout can't be split
- [x] `sign_off` on that claim records the handler, the time and a $1,200.00 payment, and the claim is decided
- [x] Signing off twice, paying twice, paying a declined claim, and signing off a claim that isn't waiting for it each return 409
- [x] Starting a claim that isn't waiting returns 409
- [x] An approval of $0, a decline with a payout and an unknown decision each return 422
- [x] Releasing an in-progress claim makes it waiting again with no decision, and a decided claim can't be released
- [x] `npm run check:python` passes

## Phase 3: The agent

Build the UnderCover Agent on `create_agent`, keeping the skeleton's entry point `run(claim_id, thread_id)`.

- `backend/instructions.md`: the agent's instructions. They cover its role, the order to work in, when to approve, decline or refer, working out the payout by section 10 of the wording, and a reason of two or three sentences that names the section. They follow the spec and the policy wording only. Nothing from the claims manual goes in, such as the third-claim rule or meals without receipts.
- `get_instructions` returns those instructions followed by the policy wording.
- `agent/tools.py`: five tools, one for each operation marked in the API table. The claim id comes from the run's context.
- `agent/main.py`: `run` starts the claim, streams the agent's work and posts each step as it happens in plain words, such as "Read the policy" or "Payment blocked: needs a handler's sign-off". It always releases a claim that's left unfinished, including after Ctrl+C.
- A limit of 40 graph steps for each claim. LangChain's default is 9,999, which could let a confused model run up a bill.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order and `uv run -m agent CLM-1001` works one. It prints one line per claim. If a claim fails, it carries on with the rest, lists the failures at the end and exits with code 1.

Success criteria:

- [x] With a stub model, a test runs a claim from start to paid, and the steps are recorded in order
- [x] With a stub model that approves $1,200.00 and then tries to pay, the payment is refused, the refusal shows in the steps, and the claim waits for sign-off
- [x] With a stub model that stops without deciding, and with one that raises an error, the claim returns to waiting
- [x] A test confirms that no tool has a claim id among its arguments
- [x] A test confirms that the instructions include the full policy wording
- [x] Working the queue with a stub model takes the claims in order and skips any that aren't waiting
- [x] Live, with the backend running: `uv run -m agent CLM-1001` decides the claim, and `GET /api/claims/CLM-1001/steps` shows what it did
- [x] `npm run check:python` passes

## Phase 4: The dashboard's queue and claim pages

Replace the hello-world page with the two screens handlers use most, styled to `docs/BRAND.md`.

- `styles.css`: the brand's fonts, colors and surfaces as CSS variables. Light or dark follows the computer's setting.
- **Queue** at `/`: the number of claims in each state, then a table of claims with the customer, type, summary, amount claimed, state, decision and payout. Each row links to its claim.
- **Claim** at `/claims/CLM-1001`: the decision with its payout, section and reason at the top, then the story, items, documents, policy and claim history.
- States use Sea Green, Marigold, Coral and Cerulean as a colored dot beside a label in the normal text color. White text on Cerulean has a contrast of only 3.96 to 1, below the 4.5 that small text needs.
- `e2e/`: the tests get their own ports and a freshly seeded database. The skeleton reuses whatever is running on port 8000, so a test that signs off a claim would change your real queue.

Success criteria:

- [x] vitest covers the queue, the claim page, an unknown claim and the backend being down
- [x] A Playwright test opens the queue, sees 25 claims and follows a row to its claim
- [x] After `npm run e2e` with `npm run dev` also running, the development queue is unchanged
- [x] In the browser through the Playwright MCP server: the queue and CLM-1001 match the brand in light and dark, with no console errors, and are readable at 1440 and 390 pixels wide
- [x] Amounts read like $1,250.00, and numbers and ids are in JetBrains Mono
- [x] `npm run check` passes

## Phase 5: Live steps, sign-off and the instructions

Add what makes the pilot more than a list: watching the agent work, releasing a large payment and reading the agent's instructions.

- **Steps** on the claim page: what the agent has done, in order with times, updating while it works.
- **Sign-off** on the claim page, only when the claim is waiting for it: choose your name from the handlers, then "Sign off and pay $3,750.00". Afterward the page shows who signed off and when.
- **Instructions** at `/instructions`: the full text the agent is given, formatted and read only.

Success criteria:

- [x] vitest covers steps appearing between polls, sign-off, a refused sign-off showing its message, and the instructions
- [x] A Playwright test plays the agent through the API: the claim page shows new steps without a reload, `pay_claim` is refused over the limit, and signing off as Dana Whitfield pays the claim and marks it decided
- [x] In the browser during a live `uv run -m agent CLM-1003`: the state goes from waiting to in progress and the steps appear as they happen
- [x] The Instructions page has no way to edit the text, and its text matches `GET /api/instructions`
- [x] `npm run check` passes

## Phase 6: The full queue and handover

Run the pilot the way the claims team will, then hand it over.

- Reseed, then work all 25 claims with the default model.
- Compare six claims with answers worked out by hand from the policy wording. `data/evals/` stays closed.

| Claim | Expected | Why |
|---|---|---|
| CLM-1001 | Approve $420.00 | 19-hour delay against a 6-hour wait, under the $800 maximum |
| CLM-1003 | Approve $3,750.00, held for sign-off | $3,800 less the $50 deductible |
| CLM-1004 | Approve $186.00 | 31-hour bag delay against a 12-hour wait |
| CLM-1009 | Approve $930.00 | $980 camera within the $1,200 Electronics Plus limit, less $50 |
| CLM-1013 | Decline | 7-hour delay against a 12-hour wait |
| CLM-1017 | Refer | The police report is missing |

If one comes out wrong, I may make the general instructions clearer, but I won't write a hint for a particular claim. I'll report any that are still wrong.

**Result:** five of the six match, in the full run and in four repeats. CLM-1004 pays $74.00 every time, not $186.00. The agent pays for the underwear and toiletries but doesn't count a dress for a welcome dinner as "essential clothing", which the wording doesn't define. It's the only baggage delay claim in the queue, so an instruction about it would be a hint for one claim, and the instructions are unchanged.

Success criteria:

- [x] After `uv run -m agent`, all 25 claims are decided or waiting for sign-off, or the command names each one that failed
- [x] Every payout over $1,000 is unpaid and waiting for sign-off, and every approval of $1,000 or less is paid once for the exact amount
- [x] Every decision has a reason and names a section of the wording
- [x] The six claims above are compared with the table and the result is reported as it stands
- [x] Signing off one held claim in the browser pays it
- [x] `docs/STATUS.md` says what's built and gives the commands: `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed` and `npm run check`
- [x] `npm run check` passes, and the results are reported

The live runs should cost well under $1 in total at the model's current price on OpenRouter.

---

## Not in the pilot

From the spec: the claims manual, sign-in, real payments (a payment is a record in the database) and messages to customers.

Two limits follow from that:

- **The API trusts its callers.** With no sign-in, anyone who can reach the backend can call `sign_off` and give any handler's name. The agent can't, because it has no tool for it. The backend runs only on your own computer for now.
- **Some claims will differ from the handlers' decisions.** The handlers follow the claims manual and the agent doesn't have it.

## Decided in review

1. **Starting the agent.** We follow the spec: the screens show the queue, each claim and the agent's steps as it works. The agent is started from the command line, and the dashboard has no Start button.
2. **Disagreeing at sign-off.** If a handler thinks a held approval is wrong, they don't sign it off, and the claim stays unpaid and waiting for sign-off.
3. **Scoring against the handlers.** Left out of the pilot. `data/evals/` stays closed.
