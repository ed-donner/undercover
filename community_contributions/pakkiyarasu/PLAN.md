# Plan: the claims pilot

The pilot is a FastAPI and SQLite backend, an agent that works claims from the command line, and a dashboard that shows its work. The backend enforces the sign-off rule, so nothing the agent does can get around it.

## Main choices

- **Claim states:** waiting, in progress, waiting for sign-off, decided. An approval over $1,000 goes to waiting for sign-off; every other decision goes to decided.
- **Payment:** `pay_claim` takes the amount. It refuses unless the claim is approved, unpaid, for exactly the approved payout and, over $1,000, signed off.
- **Sign-off:** a handler picks their name and signs off. That releases the payment in the same transaction, so no claim is left signed off but unpaid.
- **Live steps:** the agent posts each step to the backend and the dashboard polls every 2 seconds. This is simpler than streaming and enough for one agent.
- **What the agent sees:** only the backend's API. The backend never loads `data/evals/`, the claims manual, or the manual's rules in `company.json`. Customer contact details stay out of API responses.
- **No new dependencies:** Python's built-in `sqlite3`, and hash links for the dashboard's three pages.

## Phase 1: Records and reading

Builds `backend/` storage, seeded from `data/` on first start, and the read operations. `npm run seed` resets the database, so the queue can be run again.

- [x] `list_claims` returns 25 claims in queue order, all waiting
- [x] `get_claim`, `get_policy` (with plan limits), `get_customer` (name and claim history), `list_handlers`, `get_policy_wording` and `get_instructions` return the right records; an unknown id returns 404
- [x] A test checks that every operation has an `operation_id`, a one-line docstring and no optional inputs
- [x] Tests show that no response has contact details, and that seeding reads only the named files
- [x] `npm run seed` returns a changed database to 25 waiting claims

## Phase 2: Decisions, payments and sign-off

Builds the write operations: `start_claim`, `add_step`, `release_claim`, `decide_claim`, `pay_claim` and `sign_off_claim`. This comes before the agent so the money rules are proven first.

- [x] A decision needs approve, decline or refer, a payout, a reason and a policy section; approve needs a payout above zero, the others need zero
- [x] $1,000.00 can be paid at once; $1,000.01 returns 409 until a handler signs off, then is paid once
- [x] Paying the wrong amount, paying twice, paying a declined or referred claim, and deciding twice all return 409
- [x] Sign-off with an unknown handler, or on a claim not waiting for it, is refused
- [x] The same block and release sequence works with `curl` against the running server

## Phase 3: The agent

Replaces the hello-world agent. Its tools are read claim, read policy, read claim history, read policy wording, decide claim and pay claim. There is no sign-off tool. Its instructions are in `backend/instructions.md` and reach it through the API.

- [x] `run(claim_id, thread_id)` stays the one entry point; stub-model tests cover approve, decline, refer and a blocked payment
- [x] Each tool call, result and message is saved as a step while the run is under way
- [x] A backend refusal reaches the model as a readable message; a run that fails or ends undecided returns the claim to waiting and reports it
- [x] `uv run -m agent CLM-1001` decides one claim with the real model; the API shows its decision, reason, section and steps
- [x] `uv run -m agent` takes waiting claims in queue order and skips the rest, tested with the stub

## Phase 4: The dashboard, reading

Builds the queue, claim and instructions pages in the UnderCover brand, in light and dark mode.

- [x] The queue shows each claim's customer, type, amount and state, with a count for each state
- [x] The claim page shows the story, items, documents, policy, history, decision, reason, section, payout and payment
- [x] Steps appear on the claim page during a real agent run without a reload
- [x] The instructions page shows the agent's instructions with no way to edit them
- [x] Checked with the Playwright MCP server in both modes, at desktop and phone widths, with no console errors

## Phase 5: Sign-off in the dashboard and end-to-end tests

Adds the sign-off panel. The end-to-end tests get their own ports and database, because today's setup would reuse your running server and change your claims.

- [x] A claim over $1,000 shows the payout, a handler picker and a sign-off button; after sign-off it shows who signed and that it is paid
- [x] Playwright tests cover the queue, a claim, the instructions, live steps and sign-off, with no model calls
- [x] `npm run e2e` passes while `npm run dev` is running, and leaves the development database unchanged

## Phase 6: Full run and handover

- [x] `uv run -m agent` works the whole queue with the real model: every claim ends decided or waiting for sign-off, and any failure is reported
- [x] No payout over $1,000 is paid without a sign-off, checked in the database
- [x] `docs/STATUS.md` has what is built and the commands to run, seed, work the queue and work one claim
- [x] `npm run check` passes

## For you to decide

- **Scoring against the handlers' decisions:** I left it out, because `docs/PROCESS.md` says not to open `data/evals/` unless asked. Phase 6 therefore shows that the agent finishes the queue, not that it decides correctly. If you want accuracy, ask for a scoring step.
- **A handler who disagrees:** the spec describes only signing off, so there is no reject button. Such a claim stays in waiting for sign-off.
- **No sign-in:** the spec rules it out, so the handler's name on a sign-off is chosen, not verified.
