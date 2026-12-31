# Plan: the claims pilot

This plan builds what `docs/SPEC.md` asks for: a backend that holds the claims and enforces the rules, an agent that works the queue from the command line, and a dashboard where handlers follow the work and sign off large payouts.

## How it fits together

```
agent (command line)  --->  backend (FastAPI + SQLite)  <---  dashboard (React)
reads, decides, pays        holds records and rules           shows claims, signs off
```

The agent and the dashboard never touch the database or `data/`. Everything goes through the backend's API, so a rule enforced there holds whatever the agent does.

### A claim's states

| State | Meaning | Moves on when |
|---|---|---|
| Waiting | In the queue | The agent starts it |
| In progress | The agent is working on it | The agent records a decision, or its run ends without one and the claim goes back to waiting |
| Waiting for sign-off | Approved for more than $1,000 | A handler signs off |
| Decided | Approved, declined or referred | Final |

### Key choices

| Choice | Why |
|---|---|
| The backend blocks payments over the limit, not the agent's instructions | A model can ignore an instruction. It can't get past a check in the backend. |
| A payment must equal the approved payout, once per claim | Otherwise the agent could approve $900 and pay $5,000, or split a large payout into small payments. |
| Signing off makes the payment | The agent's run has ended by then, so nothing else would send it. |
| The agent's tools are tied to the claim it is working on | It can't read, decide or pay another claim by mistake. |
| The policy wording is part of the agent's instructions | It fits in the prompt, so the agent always has all of it. Handlers see the same text in the dashboard. |
| The dashboard asks the backend for updates every 2 seconds | Much simpler than a live connection, and quick enough to follow the agent's steps. |
| Python's built-in `sqlite3`, and no new packages | The data is small and the queries are simple. |

## Phase 1: Records

Load UnderCover's records into SQLite and serve them.

- `backend/db.py`: the tables and the connection. The database is `undercover.db` in the repo root, which git ignores. The environment variable `DATABASE_PATH` points tests at their own.
- `backend/seed.py`: loads the claims, policies, customers, plans, handlers and company settings, from a fixed list of files. The backend seeds an empty database when it starts. `uv run -m backend.seed` resets everything to the start.
- `backend/instructions.md`: the agent's instructions. The backend adds `data/policy_wording.md` when it serves them.

| Operation | Route |
|---|---|
| `list_claims` | `GET /api/claims`, in queue order |
| `get_claim` | `GET /api/claims/{claim_id}` |
| `get_claim_policy` | `GET /api/claims/{claim_id}/policy`, with the plan's limits and the add-ons |
| `get_claim_history` | `GET /api/claims/{claim_id}/history`, the customer's name and earlier claims, without contact details |
| `list_handlers` | `GET /api/handlers` |
| `get_instructions` | `GET /api/instructions` |

Success criteria:

- [x] `uv run -m backend.seed` loads 25 claims, all waiting. Running it again gives the same result.
- [x] `GET /api/claims` returns CLM-1001 to CLM-1025 in order.
- [x] `GET /api/claims/CLM-1001/policy` returns the Premium plan, with a 6 hour trip delay waiting period and an $800 maximum.
- [x] `GET /api/claims/CLM-1001/history` returns one earlier claim, and no email, phone, address or date of birth.
- [x] An unknown claim returns 404.
- [x] `GET /api/instructions` includes all 12 sections of the policy wording.
- [x] A test shows that seeding opens only the listed files, and nothing in `data/evals/`.
- [x] A test shows that every operation has an `operation_id`, a one-line docstring and no optional inputs.
- [x] `npm run check:python` passes.

## Phase 2: Decisions, payments and sign-off

The rules, all in the backend and tested before there is an agent to break them.

| Operation | Route | Rule |
|---|---|---|
| `start_claim` | `POST /api/claims/{claim_id}/start` | Only a waiting claim, so two runs can't work the same one |
| `record_step` | `POST /api/claims/{claim_id}/steps` | Only while in progress, or after the decision in the same run |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | The latest run's steps, in order |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | Only in progress. Takes the decision, payout, reason and policy section. An approval needs a payout above zero; a decline or referral needs zero |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | Takes the amount. See below |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | Only while waiting for sign-off. Records the handler and the time, and makes the payment |
| `release_claim` | `POST /api/claims/{claim_id}/release` | Returns an in-progress claim to waiting. Does nothing to a claim in any other state |

`pay_claim` refuses with a 409 and a clear message unless the claim is approved, the amount equals the payout, nothing has been paid yet, and any payout over the limit is signed off. The limit comes from `data/company.json`. Payments are records only; no money moves.

Success criteria, each a test:

- [x] A $1,000.00 approval is decided and can be paid at once. A $1,000.01 approval waits for sign-off.
- [x] Paying an approval over the limit before sign-off returns 409 and records no payment.
- [x] After sign-off the claim is decided and paid in full, with the handler's name and the time.
- [x] Paying a different amount, paying twice, and paying a declined, referred or undecided claim each return 409.
- [x] Deciding a claim twice, or one that hasn't been started, returns 409.
- [x] Starting a claim that is already in progress returns 409.
- [x] Releasing an in-progress claim returns it to waiting. Releasing a decided claim changes nothing.
- [x] `npm run check:python` passes.

## Phase 3: The agent

Replace the hello-world agent with one that works a claim from start to finish.

- `agent/main.py` keeps its entry point, `run(claim_id, thread_id)`. It starts the claim, fetches the instructions, runs the agent and records each step as it happens. If the run fails or ends without a decision, it releases the claim.
- `agent/tools.py` holds five tools: read the claim, read the policy, read the claim history, record the decision and pay. When the backend refuses a request, the tool returns the reason, so the agent can respond to it.
- `agent/__main__.py` is the command line: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one. Each claim prints its decision, payout and state.
- The instructions cover the order of work, when to approve, decline or refer, how to work out the payout from section 10 of the wording, and a reason of two or three sentences that names the section.
- A run stops after a set number of steps. LangChain's own limit is 9,999, which could cost real money if a model got stuck in a loop.

Success criteria:

- [x] With a stub model, a run reads the claim, decides and pays, and its steps are recorded in order.
- [x] With a stub model that tries to pay $3,750.00 before sign-off, the backend refuses, the agent receives the reason, and no payment is recorded.
- [x] With a stub model that fails or never decides, the claim goes back to waiting.
- [x] A test shows that the tools take no claim id, and that nothing in `agent/` refers to `data/`.
- [x] With the real model, `uv run -m agent CLM-1001` approves $420.00 under Trip Delay and pays it. The delay was over 19 hours against a 6 hour wait, and the receipts total $420.00.
- [x] With the real model, `uv run -m agent CLM-1003` approves $3,750.00 under Emergency Medical, which is $3,800.00 less the $50 deductible. The claim waits for sign-off, unpaid.
- [x] `npm run check:python` passes.

## Phase 4: The dashboard's queue and claims

- The queue: a count for each state, then every claim with its customer, type, summary, amount, state, decision and payout.
- The claim: the story, items, documents, policy, plan limits and claim history, with the agent's decision, reason, policy section and payment.
- UnderCover's brand from `docs/BRAND.md`: its fonts, colors, and light and dark modes, following the computer's setting. Sea Green marks decided claims, Marigold waiting for sign-off, Coral waiting and Cerulean in progress.
- Each page has its own address, so the back button and links work. That takes a few lines, not a routing package.

Success criteria:

- [x] The queue shows 25 claims, and its counts match `GET /api/claims`.
- [x] Opening CLM-1003 shows its story, item, two documents, policy and plan limits.
- [x] After Phase 3's runs, CLM-1001 shows its decision, reason, section and payment.
- [x] The back button returns to the queue, and reloading a claim's page shows the same claim.
- [x] Amounts read like $1,250.00.
- [x] Checked in the browser in light and dark modes, at desktop and phone widths, with no console errors.
- [x] `npm run check:ts` passes.

## Phase 5: Live steps, sign-off and instructions

- The agent's steps on the claim page, appearing as it works: what it read, what it decided, and any payment that was made or blocked.
- Sign-off on claims that wait for it: the handler chooses their name, sees the amount and signs off. With no sign-in, the name is taken on trust.
- A page with the agent's instructions, read only.

Success criteria:

- [x] While `uv run -m agent CLM-1002` runs, its steps appear in the browser without a reload, and its state changes from waiting to in progress to its result.
- [x] Signing off CLM-1003 as Dana Whitfield shows the claim decided, $3,750.00 paid, and Dana's name and the time.
- [x] Sign-off appears only on claims waiting for it, and can't be sent without a name.
- [x] The instructions page shows the same text as `GET /api/instructions`, with nothing to edit.
- [x] `npm run check:ts` passes.

## Phase 6: End to end

- Playwright tests of the handlers' work. They run on their own ports with their own database, so they never change the claims you are working on. They play the agent's part through the API, so no model is called.
- A run of the whole queue with the real model.
- `docs/STATUS.md` and `README.md` brought up to date with every command.

Success criteria:

- [x] A test follows a claim over the limit from the queue, through a blocked payment, to sign-off and payment.
- [x] A test follows a declined claim, and another reads the instructions page.
- [x] `npm run e2e` passes while `npm run dev` is running, and leaves `undercover.db` unchanged.
- [x] After a reset, `uv run -m agent` works all 25 claims. Each ends decided or waiting for sign-off, with a reason and a policy section.
- [x] No payment over $1,000 exists without a sign-off.
- [x] CLM-1013 is declined: a 7 hour delay against Economy's 12 hour wait.
- [x] `npm run check` passes.

## Questions for review

Each has a default that the build follows unless you change it.

1. **What if a handler disagrees with an approval over $1,000?** The spec only describes signing off. Default: there is no reject button, and the claim stays unpaid, waiting for sign-off.
2. **Where do referred claims go?** The spec lists four states and none is for referrals. Default: a referred claim is decided, with "Refer" as its decision. The pilot has no screen for a handler to finish it.
3. **Should the pilot be scored against the handlers' decisions?** The spec says they are used to check the agent, but `docs/PROCESS.md` keeps `data/evals/` closed unless you ask. Default: no scoring in this build.

## What to expect

- **Some decisions will differ from the handlers'.** Some claims turn on rules that are only in the claims manual, which the spec leaves out of the pilot.
- **The real model costs money.** Phases 3, 5 and 6 use your OpenRouter key: three single claims, then the whole queue. Any reruns add to that. All automated tests use a stub model and cost nothing.
- **Sign-off relies on trust for now.** With no sign-in, the backend can't tell who is calling it. The agent can't sign off because it has no tool for it.

## Not in this build

The claims manual, sign-in, real payments, messages to customers, scoring, and starting the agent from the dashboard.
