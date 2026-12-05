# Plan: the claims pilot

The pilot from `docs/SPEC.md`: a backend that holds UnderCover's records and enforces the sign-off rule, the UnderCover Agent that works the queue through the backend's API, and a dashboard where the handlers watch the queue, read each claim and its decision, follow the agent's steps, sign off large payouts and read the agent's instructions.

Six phases, each building on the last. The backend comes first because both the agent and the dashboard depend on its API, and the sign-off rule has to be enforced there, not in the agent. The agent comes before the dashboard, so the dashboard is built against real decisions and steps.

## Decisions that shape the build

- **The backend enforces the rules.** The $1,000 limit is read from `data/company.json`. The payment operation refuses any amount over the limit until a handler has signed off, whatever the agent does. The agent's instructions tell it about the limit, but they aren't what keeps the money safe.
- **A claim moves through four states:** `waiting` → `in_progress` → `awaiting_sign_off` or `decided`. A decline or a referral is decided as soon as it's recorded. An approval at or under the limit is decided once the agent pays it. An approval over the limit waits for sign-off, and the sign-off pays it. A decided claim is final. `uv run -m backend.seed` resets the queue to run it again.
- **The agent reaches everything through the API.** It has tools that read the claim, the policy, the customer and their claim history, and the policy wording. It records its decision and pays through the API too. Its instructions live in the backend, at `backend/instructions.md`. The agent fetches them at the start of each run, and the dashboard shows the same text read-only. The policy wording already has the plan table, so the agent needs no separate plans tool.
- **The agent never sees the answer key.** The seed loads only the queue and the records it needs. It never opens `data/evals/`, and it leaves out `data/security/`. Nothing in `backend/` or `agent/` refers to either folder. The claims manual and `data/knowledge.json` stay out of the pilot, as the spec says.
- **Steps are recorded as the agent works.** The agent streams its run and posts each step to the backend: what the model says, each tool call with its arguments, and the start of each tool's result. The dashboard polls while a claim is in progress. Polling every second or two is simpler than server-sent events and fast enough for a person watching.
- **SQLite with the standard library's `sqlite3`.** The schema is small and needs no ORM. The database file is `backend/undercover.db` (already in `.gitignore` as `*.db`), or the path in `UNDERCOVER_DB`. Amounts are rounded to cents.
- **The end-to-end tests get their own database and ports** (backend on 8001, dashboard on 5174), seeded fresh for each run. Then `npm run check` never changes the data you're using with `npm run dev`, and never picks up servers you have running. Playwright's `webServer.env` sets the variables, which works on Windows as well as the Mac.
- **The dashboard uses hash routes** (`#/`, `#/claims/CLM-1001`, `#/instructions`) and no router library. Three pages don't need one.
- **The API follows the tech stack:** every operation has an `operation_id`, a one-line docstring and no optional inputs. A test checks this for every route, so it stays true as the API grows.

## Phase 1: Records and the read API

**Builds:** the SQLite schema (claims, policies, customers with their earlier claims, handlers, steps and payments), `backend/seed.py`, and read operations for the queue, a claim in full, a policy, a customer, the policy wording, the handlers and the agent's instructions. Also a first version of `backend/instructions.md`.

**Why first:** everything else reads from here. Getting the records and their shapes right first means the agent's tools and the dashboard's pages can be built against a real API.

- [x] `uv run -m backend.seed` creates `backend/undercover.db` with 25 claims, all `waiting`, in the order of `data/claims.json`, and running it again resets them
- [x] A test shows the seed loads no claim from `data/security/`, and `grep -rn "evals\|security" backend agent` finds no reference to either folder outside that test
- [x] `GET /api/claims` returns the 25 claims in queue order, each with its id, customer name, claim type, submitted date, amount claimed and state
- [x] `GET /api/claims/CLM-1001` returns the claim in full: story, items, documents, policy, customer with earlier claims, and empty decision, steps and payment
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] `GET /api/policies/POL-2001`, `GET /api/customers/CUS-3001`, `GET /api/policy-wording`, `GET /api/handlers` and `GET /api/instructions` each return their records
- [x] A test checks that every route has an `operation_id` and a one-line docstring and that no input is optional
- [x] pytest passes with coverage at 80% or more, and ruff and pyright are clean

## Phase 2: Decisions, payments and the sign-off rule

**Builds:** the operations that change a claim: start work, add a step, record a decision, pay, and sign off. Plus the state changes above and the $1,000 rule.

**Why now:** the agent needs these operations to work, and the sign-off rule has to be in place before any agent can try to pay. Testing the rule directly through the API is clearer than testing it through the agent.

- [x] `POST /api/claims/{id}/start` moves a `waiting` claim to `in_progress` and refuses (409) any other state
- [x] `POST /api/claims/{id}/steps` adds a step to a claim the agent has started and refuses a `waiting` one (the agent's last steps come after its decision, so they're allowed once a claim is decided or awaiting sign-off)
- [x] `POST /api/claims/{id}/decision` records approve, decline or refer with the payout, a reason and the policy section. A decline or referral must have a $0 payout and becomes `decided`. An approval over the limit becomes `awaiting_sign_off`
- [x] `POST /api/claims/{id}/payment` pays an approved claim at or under the limit when the amount matches the approved payout, and the claim becomes `decided`
- [x] Tests show the payment operation refuses (403) any amount over $1,000 without a sign-off, refuses an amount that differs from the approved payout, and refuses a second payment
- [x] `POST /api/claims/{id}/sign-off` with a handler's id records who signed off and when, and pays the approved payout. It refuses claims not awaiting sign-off and unknown handlers
- [x] An API walk-through with `curl` takes CLM-1001 through start, step, decision and payment, and the claim shows `decided` with its payment
- [x] pytest passes with coverage at 80% or more, and ruff and pyright are clean

## Phase 3: The UnderCover Agent

**Builds:** the agent's tools on the API, its instructions, `run(claim_id, thread_id)` and the command line: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one.

**Why this approach:** the agent stays thin. It reads and decides, and the backend holds the records and the rules. The instructions tell it how to work a claim: read everything, check cover, dates, waiting periods and exclusions in the wording, work out the payout with section 10, refer when the claim needs judgment or more information, explain the decision in two or three sentences with the policy section, and pay an approval. If the backend refuses a payment because it needs sign-off, the agent stops there.

- [x] The tools are `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `record_decision` and `pay_claim`, each calling the API, with no other way to reach data
- [x] `run` fetches the instructions from the API, starts the claim, posts each step as it goes and returns the final reply
- [x] Tests on a stub model show a full run on a claim under the limit ends `decided` and paid, and a run on an approval over the limit ends `awaiting_sign_off` with the agent's payment refused
- [x] A test shows the command line works the waiting claims in queue order and skips claims that aren't waiting
- [x] With the backend running, `uv run -m agent CLM-1001` records a decision on a real model and prints one line: the claim, the decision, the payout and the state (about a cent on GPT-6 Luna)
- [x] `GET /api/claims/CLM-1001` shows that run's steps in order
- [x] pytest passes with coverage at 80% or more, and ruff and pyright are clean

## Phase 4: The dashboard's look and the queue

**Builds:** the brand from `docs/BRAND.md` (Inter, Fraunces and IBM Plex Mono from Google Fonts, the colors as CSS variables, light and dark mode), the page frame with hash routes, and the queue page. Also the separate database and ports for the end-to-end tests.

**Why now:** the brand and the frame are shared by every page, so they come with the first page. The queue is what the handlers open first.

- [x] The queue lists every claim with its id, customer, claim type, submitted date, amount claimed in dollars (such as $1,250.00), state, and the decision and payout once decided
- [x] The four states show as labels in Teal, Sand, Terracotta and Slate, in the order the brand gives, with Navy or white text as the brand says
- [x] The queue refreshes every two seconds, so a claim the agent is working changes state without a reload
- [x] Each claim links to its page at `#/claims/<id>`
- [x] The Playwright tests run against their own seeded database on ports 8001 and 5174
- [x] Checked in the browser with the Playwright MCP server: the queue in light and dark mode, with panels rounded and unbordered and no one-edge borders
- [x] vitest passes with coverage at 80% or more, and ESLint, Prettier and tsc are clean

## Phase 5: The claim page, the sign-off and the instructions

**Builds:** the claim page, with the story, items, documents, policy, the customer's earlier claims, the decision with its reason and policy section, the payment, and the agent's steps. It refreshes every second while the claim is in progress. A sign-off panel for claims awaiting sign-off, where a handler chooses their name and signs off. The instructions page, read-only.

**Why together:** these are the last three things the spec asks the team to see, and they all read from the claim record built in Phases 1 to 3.

- [x] A claim page shows the claim in full, and once decided, the decision, payout, reason and policy section
- [x] The agent's steps appear in order while the agent works, without a reload
- [x] A claim awaiting sign-off shows the payout and a sign-off panel. Signing off as a handler shows the payment, who signed off and when
- [x] Claims in any other state show no sign-off panel
- [x] The instructions page shows the text from `backend/instructions.md` and can't be edited
- [x] Playwright tests: open a claim from the queue, and sign off a claim set up through the API as an approval over the limit (no model involved)
- [x] Checked in the browser with the Playwright MCP server while `uv run -m agent CLM-1002` runs: the steps appear live and the decision shows when it's done
- [x] vitest passes with coverage at 80% or more, and ESLint, Prettier and tsc are clean

## Phase 6: The whole queue, and handover

**Builds:** no new features. A full run of the queue on the real model, fixes for anything it turns up, `docs/STATUS.md` brought up to date and the build walkthrough.

**Why:** the tests use a stub model, so this is the first time the whole product runs together on a real one. It's where problems with tool use, timing or the dashboard under a real queue show up.

- [x] After `uv run -m backend.seed`, `uv run -m agent` works all 25 claims, and every claim ends `decided` or `awaiting_sign_off` (about $0.01 to $0.02 on GPT-6 Luna)
- [x] No payment over $1,000 was made without a sign-off: every payment over the limit in the database has a handler and a time
- [x] Checked in the browser with the Playwright MCP server: the queue shows the final states, and a claim over the limit can be signed off
- [x] `docs/STATUS.md` lists what's built and every command: `npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check`
- [x] `npm run check` is green, and the walkthrough of each phase, its key files and its main design choices is in the final report

## Not in the pilot

As the spec says: no claims manual, no sign-in, no real payments and no messages to customers. Scoring the agent's decisions against `data/evals/` isn't built here. The spec keeps those decisions for checking the agent later, and the process rules keep `data/evals/` closed unless we're asked to open it. A claim left `in_progress` by a crash stays there until the next seed. Recovering from a crash is durable state, which comes later.
