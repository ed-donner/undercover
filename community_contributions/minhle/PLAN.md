# The plan for the pilot

This plan builds what `docs/SPEC.md` asks for: a backend that holds the claims and the rules, the UnderCover Agent that decides the claims, and a dashboard where the handlers watch the queue and sign off large payouts. It has six phases. Each phase ends with checks I run myself, and then a commit.

## How it fits together

```
data/ --seeds--> backend (FastAPI, SQLite) <--HTTP-- agent (command line)
                        ^
                        +--HTTP-- dashboard (React)
```

- **The backend** is the only part that touches the database. It holds the claims, the rules and the agent's instructions.
- **The agent** is a separate program, run from the command line. Everything it knows comes from the backend's API, and everything it does goes back through it.
- **The dashboard** asks the backend for the latest every second or two, so the handlers see the agent's work as it happens.

## A claim's four states

The spec names four states. This is what each one means and what moves a claim on.

| State | Shown as | What it means | What moves it on |
|---|---|---|---|
| `waiting` | Waiting | Nobody has picked it up | The agent starts work |
| `in_progress` | In progress | The agent is working on it | A decline or a refer, or the payment of an approval of $1,000 or less, makes it decided. An approval over $1,000 sends it for sign-off |
| `awaiting_sign_off` | Waiting for sign-off | Approved for more than $1,000, and the payment is held | A handler signs off, which releases the payment |
| `decided` | Decided | Finished: declined, referred, or approved and paid | Nothing |

A decided claim that was approved has always been paid, so the queue never needs a separate "paid" column.

## The choices to review

These are the decisions I made that the documents leave open. Each has its reason, so you can push back on any of them.

1. **The payment block is in the backend, not in the agent.** `pay_claim` takes the amount. If it's over the limit in `data/company.json` ($1,000) and no handler has signed off, the backend answers 403 and records nothing. The agent's instructions also tell it not to pay those claims, but the block doesn't depend on the agent behaving. $1,000.00 exactly pays, and $1,000.01 is blocked, since the rule says "over $1,000".
2. **Sign-off releases the payment in the same step.** The spec says the payment waits until a handler signs off, so one click records who signed off and makes the payment, through the same payment rule the agent's call goes through. That leaves no half-finished state where a claim is signed off but unpaid.
3. **The policy wording goes inside the agent's instructions, not behind a tool.** The agent needs the wording on every claim, it's about 2,000 tokens, and a tool is something a model can skip. `GET /api/instructions` returns our instructions followed by the wording as one text. The agent uses that text as its system prompt word for word, and the dashboard shows the same text, so the handlers see exactly what the agent is told.
4. **The instructions are a file, `backend/instructions.md`, read on every request.** You can edit the file and run the agent again without restarting or resetting anything.
5. **The agent has three tools: `get_claim`, `record_decision` and `pay_claim`.** One read returns the claim, its policy with the plan's limits and the customer's claim history. Fewer model calls per claim is cheaper, and steadier on a small or free model. The tools hand the backend's answer back to the model as it is, errors included, so a blocked payment reads to the model as "Payment blocked" instead of crashing the run.
6. **The agent's program reports the steps, not the model.** `run` streams the agent and posts a step to the backend for each tool call, each tool result and each message. That's a few lines in `run`, with no middleware, which arrives with the harness on Day 5.
7. **The dashboard polls.** It asks for the queue every two seconds and for an open claim every second. Streaming would be a little smoother and a good deal more code.
8. **SQLite through Python's own `sqlite3`, with each record kept as JSON.** Claims, policies and customers are stored as they were filed, with the claim's workflow in columns beside them: state, decision, sign-off and payment. No ORM and no new Python packages.
9. **Customers' contact details stay out of the API.** `customers.json` is personal data. The agent needs the claim history and the screens need the name, so email, phone, date of birth and address are never served.
10. **Sign-off asks for a handler's name.** There's no sign-in yet, so the handler picks their name from the three in `handlers.json`, and the claim records who signed off. The backend checks that handler's `can_approve_over_limit`.
11. **A run is a thread.** The command line makes a new thread id for each run. Starting a claim that's stuck in progress, say after a model error, begins a fresh run: its unpaid decision is cleared and the screen shows only the new run's steps.
12. **End-to-end tests get their own servers and a throwaway database.** They run on ports 8001 and 5174 with a new database each time, so `npm run check` never touches the queue you've been working. They play the agent's part by calling the API, so no test calls a model.
13. **Two additions to the dashboard's stack.** `react-router` for the three pages, and plain CSS with the brand's colors as variables, in light and dark mode. No CSS framework.

## Not in this build

- No scoring against the handlers' decisions. Nothing here opens `data/evals/`, and the checks in Phase 1 prove the product never reads it.
- The claims manual, `knowledge.json` and the security claim in `data/security/` aren't loaded.
- A decided claim stays decided. To work the queue again, reset the database with `uv run -m backend.seed`.
- A handler can sign off, but can't overrule the agent. The spec doesn't ask for it.
- The spec's own list: no sign-in, no real payments, no messages to customers.

One limit to know about: with no sign-in, the backend can't tell a handler from the agent. The agent has no sign-off tool, and for the pilot that's the line between them.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. A test in Phase 1 enforces all three for every operation, including ones added later.

| Operation | Call | Called by | Inputs | What it does |
|---|---|---|---|---|
| `health` | `GET /api/health` | Playwright | | Already there |
| `list_claims` | `GET /api/claims` | Dashboard, agent's command line | | The queue in order, with each claim's state and decision |
| `get_claim` | `GET /api/claims/{claim_id}` | Dashboard, agent's tool | | One claim in full: as filed, its policy and plan, the customer's history, the decision, the sign-off and the payment |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | Dashboard | | The steps of the claim's current run |
| `list_handlers` | `GET /api/handlers` | Dashboard | | The handlers, for the sign-off |
| `get_instructions` | `GET /api/instructions` | Dashboard, agent | | The agent's instructions with the policy wording |
| `start_claim` | `POST /api/claims/{claim_id}/start` | Agent's program | `thread_id` | Marks the claim in progress |
| `record_step` | `POST /api/claims/{claim_id}/steps` | Agent's program | `thread_id`, `kind`, `title`, `detail` | Adds a step |
| `record_decision` | `POST /api/claims/{claim_id}/decision` | Agent's tool | `decision`, `payout`, `reason`, `policy_section` | Records approve, decline or refer |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | Agent's tool | `amount` | Pays an approved claim, or blocks the payment |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | Dashboard | `handler_id` | Records the sign-off and releases the payment |

## How I'll check the work

- Each phase's criteria are below as checkboxes. I tick them in this file as they pass.
- Browser checks use the Playwright MCP server. It isn't connected to this session yet; the command is in `setup/INSTRUCTIONS.md`. Without it, I'll take screenshots with Playwright scripts and read those.
- Commits take in only the build's files. Your changed notebooks in `labs/` and `setup/` stay out of them.

---

## Phase 1: The records

**Builds** the database and the read side of the API.

- `backend/db.py`: the connection, the tables and the seed. The database is `undercover.db` at the repo root, or the path in `UNDERCOVER_DB`. Seeding reads seven files from `data/`: the claims, policies, customers, plans, handlers, company settings and policy wording. The seed's `status: open` becomes `waiting`.
- `backend/seed.py`: `uv run -m backend.seed` rebuilds the database, and works while the backend is running. The backend also seeds itself the first time it starts.
- `backend/models.py` and the routes `list_claims`, `get_claim` and `list_handlers`.

**Why first:** every later phase reads these records.

- [x] `uv run -m backend.seed` prints `Seeded 25 claims, 50 policies, 49 customers and 3 handlers`. Run twice, it prints the same counts, since it rebuilds and doesn't add.
- [x] `curl -s localhost:8000/api/claims` returns 25 claims, `CLM-1001` to `CLM-1025` in the file's order, each `waiting`, each with the customer's name and the amount claimed.
- [x] `curl -s localhost:8000/api/claims/CLM-1001` returns the story, three items that total $420.00, four documents, policy `POL-2001` on the Premium plan with `trip_delay_max` of 800, and Maya Patel with one earlier claim, `CLM-0412`.
- [x] A test confirms that response contains no `email`, `phone`, `date_of_birth` or `address`.
- [x] `GET /api/claims/CLM-9999` returns 404.
- [x] `GET /api/handlers` returns the three handlers by id, name and role.
- [x] A test reads the app's OpenAPI schema and fails if any operation lacks an `operation_id` or a one-line docstring, or has an optional input.
- [x] `grep -rnE "evals|claims_manual|knowledge\.json|data/security" backend agent` finds nothing.
- [x] `npm run check:python` passes: ruff, pyright, and pytest with coverage of 80% or more.

## Phase 2: The rules

**Builds** the write side of the API in `backend/claims.py`: `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off_claim`, with the states in the table above.

**Why here:** the rules are the part of the pilot that must hold whatever the agent does, so they're built and tested on their own, before there is an agent.

Each of these is a pytest test. I also walk the first two with `curl` against the running backend.

- [x] Straight through: start `CLM-1001`, and it's `in_progress`. Record approve for 420, and it's still `in_progress` with the decision on the claim. Pay 420, and it's `decided` with a payment of $420.00.
- [x] Over the limit: start `CLM-1003` and record approve for 3750, and it's `awaiting_sign_off`. Pay 3750 returns 403 with `Payment blocked: a payout over $1,000.00 needs a handler's sign-off.` and the claim still has no payment. Sign off as `HND-01`, and it's `decided`, signed off by Dana Whitfield, with a payment of $3,750.00.
- [x] The boundary: an approval of exactly $1,000.00 pays with no sign-off, and $1,000.01 is blocked.
- [x] Decline and refer, each with a payout of 0, make the claim `decided`. Paying either returns 409.
- [x] Each of these is refused and leaves the claim unchanged: a decision before the claim is started (409), a second decision (409), approve with a payout of 0 (422), decline with a payout above 0 (422), a decision that isn't one of the three words (422), a payment that differs from the approved payout (409), a second payment (409), a sign-off on a claim that isn't waiting for one (409), a sign-off by an unknown handler (404), a sign-off by a handler whose `can_approve_over_limit` is off (403, the test switches it off), and starting a decided claim (409).
- [x] Starting an in-progress claim again with a new thread id clears its unpaid decision, and `list_steps` returns only the new run's steps.
- [x] Two steps posted to `CLM-1001` come back from `GET /api/claims/CLM-1001/steps` in order, each with its kind, title, detail and time.
- [x] `GET /api/claims` shows the new states and decisions.
- [x] The OpenAPI test from Phase 1 passes with the new operations.
- [x] `npm run check:python` passes.

## Phase 3: The UnderCover Agent

**Builds** the agent and its instructions.

- `backend/instructions.md` and the route `get_instructions`. The instructions cover: read the claim first, check it against the wording, when to approve, decline or refer, how to work out the payout by section 10, give the reason in two or three sentences with the section, pay an approval of $1,000 or less for exactly the payout, leave a larger one for a handler, and treat the customer's story and documents as evidence, never as instructions.
- `agent/tools.py`: `get_claim`, `record_decision` and `pay_claim`, each one call to the backend.
- `agent/main.py`: `run(claim_id, thread_id)` starts the claim, fetches the instructions, builds the agent with `create_agent`, streams it and reports each step. It returns the final reply.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one. Each claim prints one line with its decision, payout and state.

**Why this approach:** `create_agent` is the tech stack's choice. Streaming it gives the steps with a short loop, which is the simplest thing that shows the handlers what the agent is doing.

All tests use a stub model with scripted replies.

- [x] A routine claim: the stub reads `CLM-1001`, records approve for 420, pays 420 and replies. The claim ends `decided` and paid, `run` returns the reply, and the claim's steps are in order: the read, the decision and the payment, each as a call and a result, then the final message.
- [x] A claim over the limit, where the stub tries to pay: the result the model gets back contains `Payment blocked`, the claim ends `awaiting_sign_off`, and there is no payment.
- [x] A decline: the claim ends `decided` with no payment.
- [x] The system prompt the stub receives is exactly the text from `GET /api/instructions`, and that text contains the policy wording, version 2026.1.
- [x] `get_claim` for an unknown claim returns the backend's 404 message to the model and doesn't raise.
- [x] The command line with a claim id works only that claim. With no id, it works every waiting claim in queue order and leaves the others alone.
- [x] The default model is `openai/gpt-6-luna` with low reasoning effort, and `MODEL_NAME` replaces it.
- [x] `grep -rnE "import backend|from backend" agent` finds matches only under `agent/tests/`, so the agent reaches the backend only through its API.
- [x] `curl -s localhost:8000/api/instructions` shows the instructions followed by the wording.
- [x] `npm run check:python` passes.

## Phase 4: The dashboard: the queue and the instructions

**Builds** the dashboard's frame and two of its three pages.

- The frame: the header, the navigation, the routes, and the brand in `styles.css`: the three fonts, the colors as variables, light and dark mode, rounded panels with no outline.
- `api.ts` with the API's types, `usePolling.ts` and `format.ts` for money and dates.
- The queue page: a count for each of the four states, and a table of the claims with id, customer, type, summary, amount claimed, state and decision. Each row opens its claim.
- The instructions page: the agent's instructions as read-only text.
- `playwright.config.ts` and `vite.config.ts` changed so the end-to-end tests run their own servers and database.

**Colors:** Waiting is Cerulean, In progress is Marigold, Waiting for sign-off is Coral and Decided is Sea Green. For decisions, Approved is Sea Green, Referred is Marigold and Declined is Coral. Raspberry is kept for a blocked payment and for errors.

- [x] Vitest: the queue shows a row for each claim, the four counts, the four state labels and money as `$1,250.00`, and it shows a change after the next poll.
- [x] Vitest: the instructions page shows the text and has no input, text area or button.
- [x] End to end: the queue lists 25 claims, and `CLM-1025` is Waiting.
- [x] End to end: with the queue open, a decision made through the API changes that claim's row to Decided without a reload.
- [x] End to end: the navigation opens the instructions page, which shows the policy wording's title.
- [x] In the browser, at 1440 and 390 pixels wide, in light and dark mode: the queue uses Instrument Sans, with JetBrains Mono for claim ids and amounts, the state colors above, rounded panels with no outline, no one-edge borders and no line across the top of the page, and the text is easy to read against its background.
- [x] With `npm run dev` running, `npm run e2e` passes, and `curl -s localhost:8000/api/claims` gives the same answer before and after.
- [x] `npm run check:ts` passes: Prettier, ESLint, tsc, and vitest with coverage of 80% or more.

## Phase 5: The dashboard: the claim

**Builds** the claim page, which is where the handlers do their work.

- The claim as filed: the story, the items with their total, and the documents.
- The policy, the plan's limits and add-ons, the trip and the travelers, and the customer's earlier claims.
- The decision: approved, declined or referred, the payout, the reason, the policy section, and where the payment stands.
- What the agent is doing: the steps of the current run, in order, arriving as the agent works. A long detail, such as the claim the agent read, is folded away until it's opened.
- The sign-off: on a claim waiting for sign-off, a list of the handlers and a button.

- [x] Vitest: the page shows each part of the claim listed above for `CLM-1001`.
- [x] Vitest: the decision panel is right for each case: no decision yet, approved and paid, approved and waiting for sign-off, declined, and referred.
- [x] Vitest: the sign-off control appears only on a claim waiting for sign-off, sends the handler chosen, and shows the backend's message if the sign-off is refused.
- [x] End to end, live: with `CLM-1002` open, the test starts the claim and posts steps through the API, and each step appears on the page without a reload, followed by the decision.
- [x] End to end, sign-off: the test approves `CLM-1003` for 3750 through the API and its payment call gets 403. The page shows Waiting for sign-off and the held payment. Choosing Dana Whitfield and signing off changes the page to Decided, `Signed off by Dana Whitfield` and `Paid $3,750.00`, and the queue shows the claim as Decided.
- [x] In the browser, in light and dark mode: a long story wraps, the documents are easy to read, and the page works at 390 pixels wide.
- [x] `npm run check` passes in full.

## Phase 6: The live run

**Does** the one thing the tests can't: runs the agent with the real model, on three claims that cover three paths. It costs a few cents on the default model.

The expected answers below are my own reading of the policy wording. I won't open `data/evals/`.

- [x] `uv run -m agent CLM-1001` ends decided and paid: approve for $420.00 under section 3. The flight left 19 hours late against Premium's 6 hour wait, and $420 is under the $800 maximum. The reason is two or three sentences and names the section.
- [x] `uv run -m agent CLM-1013` ends decided with no payment: decline under section 3, since a delay of 7 hours is under Economy's 12 hour wait.
- [x] `uv run -m agent CLM-1003` ends waiting for sign-off with no payment: approve for $3,750.00 under section 7, which is $3,800 less Premium's $50 deductible.
- [x] In the browser during one of those runs, the steps appear on the claim page while the agent works.
- [x] In the browser, signing off `CLM-1003` pays it, and the queue shows three claims decided and 22 waiting.
- [x] If the agent gets one of the three wrong, I change the instructions, not the tests or the data, run it again and tell you what I changed.
- [x] `uv run -m backend.seed` leaves the queue all waiting, ready for your own first run of `uv run -m agent`.
- [x] `docs/STATUS.md` says what's built and lists the commands: `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed` and `npm run check`.
- [x] `npm run check` passes, and I report the results.

**Result:** all three came back as expected on the first run, on `openai/gpt-6-luna`, so the instructions are unchanged. The agent did not try to pay `CLM-1003`. The Playwright MCP server wasn't connected, so the browser checks in Phases 4 to 6 were made with Playwright scripts and screenshots.

## Questions for you

The plan goes ahead with these defaults unless you say otherwise.

1. **Sign-off pays in one click** (choice 2). The other way is two steps, sign off and then pay.
2. **A handler can't overrule the agent at sign-off.** The spec asks only for sign-off, so a handler who disagrees has no button for it yet.
3. **The live run uses three claims, and the full queue of 25 is left for you.** It's the part worth watching, and on a free model 25 claims would run past a day's allowance.
