# Plan: the compensation pilot

This plan builds the pilot in `SPEC.md` on top of the hello-world skeleton, in seven phases. That is one more than usual: the skeleton's pre-commit hook and Playwright tests are not in place yet, so they come first and check every phase after them. Each phase leaves `npm run check` green and is committed before the next one starts.

When it's done, the backend holds the claims queue in SQLite and enforces the $2,000 sign-off rule. The Herdwatch Agent works claims through the backend's API and records each step as it goes. The dashboard shows the queue, each claim in full with its ranch, the agent's steps while it works, and the agent's instructions, and it lets a supervisor sign off large payments.

## Design

### Claim states

| State | Meaning | Label on screen |
| --- | --- | --- |
| `waiting` | In the queue, not started | Waiting |
| `in_progress` | The agent is working on it | In progress |
| `waiting_for_sign_off` | Decided with a payment over $2,000, and the payment is held | Waiting for sign-off |
| `decided` | Decided within the limit, declined, referred, or signed off | Decided |

The seed data marks every claim `waiting`. A claim moves `waiting` → `in_progress` → `decided`, or `waiting` → `in_progress` → `waiting_for_sign_off` → `decided`.

### Decisions

From section 8 of the program rules:

| Decision | When | Amount | Label on screen |
| --- | --- | --- | --- |
| `pay` | Every animal qualifies and is paid its full market value | Above zero | Pay |
| `partly_pay` | Some animals don't qualify, or a reduction applies | Above zero | Partly pay |
| `decline` | No animal qualifies | Zero | Decline |
| `refer` | The investigator and the vet disagree, or information is missing | Zero | Refer |

### Database

- SQLite through Python's built-in `sqlite3`, with no ORM. The file path comes from the environment variable `HERDWATCH_DB`, and defaults to `herdwatch.db` at the repo root, which git already ignores.
- Tables: claims, ranches, herds, officers, settings, decisions, payments and steps. A claim's animals, investigation and vet's findings, and a ranch's prevention measures and claim history, are stored as JSON text. The settings table holds the program settings, the price table and the program rules.
- The backend creates and seeds the database from `data/` when it starts and the file is missing. `uv run -m backend.seed` rebuilds it from scratch.
- Seeding reads `program.json`, `price_table.json`, `program_rules.md`, `ranches.json`, `herds.json`, `officers.json` and `claims.json`. It never reads `data/evals/` or `data/security/`, and it leaves out the sightings and the handbook, which the pilot doesn't use.
- The $2,000 limit is read from `payment_signoff_limit` in `program.json`, not written into the code.

Why: plain `sqlite3` keeps the backend small, and JSON text suits the nested parts because nothing queries inside them.

### Personal data

The model never receives a customer's personal data: no owner's name, ranch name, email or phone, in any field or in the free text.

- The agent reads a claim only through `get_case_file`, which the backend builds for the agent. It carries the claim with its ranch id, and the ranch's county, prevention measures, herds and claim history. It leaves out the owner's name, the ranch name, the email and the phone.
- The backend cleans every text in the case file, not only chosen fields. It replaces anything shaped like an email address or a phone number with "[removed]", and every ranch's name with "the ranch" and every owner's full name, first name or last name with "the rancher", not only the claim's own ranch. A first or last name on its own only matches when capitalized, so a surname such as Price leaves the word "price" alone.
- The dashboard is for the officers, not the model, so `get_claim` and `get_ranch` still show the ranch name and the owner's name. Neither returns an email or phone, since no screen needs them.
- The agent has no tool that returns `list_claims`, `get_claim`, `get_ranch` or `list_officers`.
- The investigator's, vet's and officers' names are the Department's own staff, not customers, and stay in the case file.

Why: keeping the de-identified view in the backend means the agent cannot reach personal data whatever it asks for, and one test over every claim can prove it.

### API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. The agent's tools are named after the operations they call.

| Operation | Route | What it does |
| --- | --- | --- |
| `health` | `GET /api/health` | Already built |
| `list_claims` | `GET /api/claims` | The queue: id, ranch name, county, species, head count, predator claimed, discovered date, status, decision and amount |
| `get_claim` | `GET /api/claims/{claim_id}` | The claim in full: dates, location, animals, the rancher's report, the investigation and the vet's findings, with its thread id, decision, payment and sign-off |
| `get_ranch` | `GET /api/ranches/{ranch_id}` | For the dashboard: the ranch with its name, owner, county, prevention measures and their dates, registered herds and claim history, without the owner's email or phone |
| `get_case_file` | `GET /api/claims/{claim_id}/case-file` | For the agent: the claim and its ranch's county, prevention measures, herds and claim history, with no owner's name, ranch name, email or phone, and those removed from the free text |
| `get_price_table` | `GET /api/price-table` | The price table: the seasons and the price of each species and class |
| `get_instructions` | `GET /api/instructions` | The agent's instructions followed by the program rules |
| `list_officers` | `GET /api/officers` | The officers: id, name, role and whether they can sign off |
| `start_claim` | `POST /api/claims/{claim_id}/start` | Body `{thread_id}`. Moves a waiting claim to in progress |
| `record_step` | `POST /api/claims/{claim_id}/steps` | Body `{kind, content}`. Adds one step of the agent's work |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | The steps in order, with times |
| `record_decision` | `POST /api/claims/{claim_id}/decision` | Body `{decision, amount, section, reason}` |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | Body `{amount}`. Pays a claim decided as pay or partly pay |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | Body `{officer_id}`. A supervisor signs off a held payment, which releases it |

Rules the backend enforces:

- `record_decision` needs a claim in progress (409 otherwise). `decision` is one of the four above. `pay` and `partly_pay` need an amount above zero, and `decline` and `refer` an amount of zero. `section` and `reason` can't be empty (422 for each of these). A pay or partly pay over the limit moves the claim to `waiting_for_sign_off`. Every other decision moves it to `decided`.
- `pay_claim` needs a claim decided as pay or partly pay (409), so a declined or referred claim is never paid. It needs no earlier payment (409) and an amount equal to the decided amount (422). If the amount is over the limit and no supervisor has signed off, it returns 403 with "A payment over $2,000.00 needs a supervisor's sign-off" and records nothing. The agent can try to pay, but the backend refuses.
- `sign_off_claim` needs a claim waiting for sign-off (409) and a known officer (404) who can sign off (403). It records the officer's name, pays the decided amount, and moves the claim to `decided`.
- Unknown ids return 404.

Why: the block lives in the backend, so it holds whatever the agent does. The agent has no sign-off tool, so it can never release its own payment. Paying at sign-off means a held payment can't be forgotten once a supervisor approves it.

### Agent

- Tools: `get_case_file`, `get_price_table`, `record_decision` and `pay_claim`. The agent has no tool for signing off, recording steps, reading the queue, or reading a claim or ranch with personal data. Each tool returns the backend's JSON. A refused request goes back to the model as the backend's error message, so the run carries on.
- `run(claim_id, thread_id)` calls `start_claim`, fetches its system prompt from `get_instructions`, then streams the agent with an in-memory checkpointer keyed by the thread id. It records every message as a step as it arrives: each tool call (`tool_call`), each tool result (`tool_result`) and the model's text (`message`).
- The instructions live in `backend/instructions.md`, and the backend serves them together with the program rules. They are written from the program rules alone. They tell the agent to read the case file and the price table, then check each animal against sections 1, 2, 3, 6 and 7. If the investigator and the vet disagree on the cause of death, it refers the claim. Otherwise it works out each animal's payment with sections 4 and 5, using the vet's weight or the standard weight for cattle and never the rancher's estimate, rounds each to the cent and adds them up. It records one decision with the section it relied on and a reason of two or three sentences. Finally it pays a pay or partly pay decision, knowing that payments over $2,000 are held for a supervisor's sign-off.
- `uv run -m agent HW-1001` works one claim. `uv run -m agent` works every waiting claim in the queue (phase 7). Each claim gets a new thread id.
- The model stays as built: `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME` if set. Output is capped at 8,192 tokens: without a cap each request reserves 65,536, more than the OpenRouter key's credit allows, and a decision needs far fewer.

Why: `run()` records the steps, not the model, so the record is complete whatever the model does.

### Dashboard

- React Router with three pages: the queue (`/`), a claim (`/claims/:claimId`) and the instructions (`/instructions`), plus a header linking to the queue and the instructions.
- It fetches through a typed client in `dashboard/src/api.ts`. The queue and a claim page refresh every two seconds, so a page opened before the agent starts still shows its work. Refreshing stops if the claim doesn't exist.
- A claim page shows the claim in full, its ranch, the decision with its payment status, the agent's steps and, while the claim waits for sign-off, a form to sign it off as one of the officers who can.
- There is no `docs/BRAND.md` yet, so the styling is plain and readable, in one stylesheet: system fonts, a monospace font for ids and amounts, light and dark mode following the system setting, and a colored label for each state and decision. Money is shown like $1,598.00. Brand styling comes once `BRAND.md` exists.

### End-to-end tests

Playwright runs its own backend on port 8001, with a fresh database at `e2e/herdwatch.db`, and its own dashboard on port 5174. The dashboard reads its proxy target from `HERDWATCH_API`, which defaults to `http://127.0.0.1:8000`. Neither server is reused, so `npm run e2e` works while `npm run dev` is running. Vite 8.4 refuses a second dev server for the same project and mode, so the end-to-end dashboard runs in its own mode, `--mode e2e`. The tests stand in for the agent by calling the API through the dashboard's proxy. Each test works on its own claim, so the tests can run in any order.

### How the criteria are checked

- API calls run against `npm run dev` on a freshly seeded database (`uv run -m backend.seed`). Reads are written as `curl.exe -s ...`, which works in PowerShell and Git Bash. Writes are described by operation and body.
- Searches use `git grep --untracked`, which works in both shells.
- Pages are checked in the browser with the Playwright MCP server at `http://localhost:5173`. It is not connected yet. Add it before phase 5 with `claude mcp add playwright -- cmd /c npx @playwright/mcp@latest`.
- Tests never call a model. Only the criteria marked "Live" use the real model through OpenRouter.
- The amounts expected in live criteria are worked out from the program rules, never from `data/evals/`.

## Phase 1: The pre-commit hook and Playwright

Finish the skeleton, as `docs/STATUS.md` lists. Add lefthook, installed by a `prepare` script when `npm install` runs. npm 11.16 enforces `allowScripts`, so `package.json` allows lefthook's install script. The hook formats the staged files, then runs the Python or TypeScript checks for the part that changed. Add Playwright with one test of the health page on its own servers, bring `e2e/` and the Playwright config under Prettier, ESLint and tsc, and add `npm run e2e` to `npm run check`.

- [x] `npm install` runs `prepare`, which installs the hook and Playwright's Chromium, and `.git/hooks/pre-commit` exists afterwards
- [x] `npm run e2e` runs `e2e/health.spec.ts`, which opens the dashboard and finds "Backend: up", and passes
- [x] `npm run e2e` passes while `npm run dev` is running
- [x] `npm run check` runs the Python checks, the TypeScript checks (now covering `e2e/` and `playwright.config.ts`) and the end-to-end tests, and passes
- [x] With a deliberately failing pytest test staged, `git commit` is refused by the hook. Once the test is removed, the commit goes through
- [x] `docs/STATUS.md` no longer lists the hook and Playwright as to do

## Phase 2: The database and the read API

Build the database, the seeding, and the read operations `list_claims`, `get_claim`, `get_ranch`, `get_case_file`, `get_price_table` and `list_officers`. Add a pytest check that the OpenAPI schema follows the API rules. The end-to-end backend seeds its own database.

- [x] `uv run -m backend.seed` prints `Seeded 25 claims, 15 ranches, 17 herds and 3 officers into herdwatch.db`
- [x] `curl.exe -s localhost:8000/api/claims` returns 25 claims in id order, all `waiting`. The first is `HW-1001` for Copper Creek Ranch in Alder, cattle, 1 head, `gray_wolf`, discovered on 2026-10-12
- [x] `curl.exe -s localhost:8000/api/claims/HW-1001` returns the rancher's report, 1 animal, the investigation by Mara Ortega rated `confirmed`, the vet's findings with a weight of 470 lb, status `waiting` and no decision
- [x] `curl.exe -s localhost:8000/api/ranches/RN-101` returns Copper Creek Ranch in Alder, predator fencing on file since 2024-05-01, one herd `HD-1011` branded Copper C and no claim history, with no `email` or `phone`
- [x] `curl.exe -s localhost:8000/api/ranches/RN-105` returns two earlier claims, `HW-0455` and `HW-0571`
- [x] `curl.exe -s localhost:8000/api/claims/HW-1001/case-file` returns the claim with ranch id `RN-101`, county Alder, predator fencing since 2024-05-01, herd `HD-1011` and no claim history, and contains neither "Copper Creek Ranch" nor "Dale Hartwell"
- [x] A pytest test builds the case file for all 25 claims and finds no ranch's owner name, ranch name, email or phone anywhere in any of them
- [x] A pytest test gives a claim a rancher's report that names its owner, its ranch, its email and its phone, and the case file shows "the rancher", "the ranch" and "[removed]" in their place
- [x] `curl.exe -s localhost:8000/api/price-table` returns version 2026.1, both seasons and 11 prices
- [x] `curl.exe -s localhost:8000/api/officers` returns the 3 officers, and only Dana Whitaker can sign off
- [x] `HW-9999` and `RN-999` each return 404
- [x] A pytest test reads `/openapi.json` and passes: every operation has an `operation_id` and a one-line description, every parameter is required, and every request body property is required
- [x] After deleting `herdwatch.db` and starting the backend, `curl.exe -s localhost:8000/api/claims` again returns 25 claims
- [x] pytest uses a temporary database: the modified time of `herdwatch.db` is the same before and after `uv run pytest`
- [x] `git grep -n --untracked evals -- backend agent dashboard/src` finds nothing
- [x] `npm run e2e` passes while `npm run dev` is running
- [x] `npm run check` passes

## Phase 3: Deciding, paying and signing off

Add `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off_claim`, with the rules above. `get_claim` now includes the thread id, decision, payment and sign-off.

- [x] pytest covers every rule in the design, including each 403, 404, 409 and 422
- [x] `start_claim` on `HW-1001` returns status `in_progress`, and a second call returns 409
- [x] `record_decision` on a waiting claim returns 409
- [x] `record_step` twice, then `list_steps`, returns both steps in order with times
- [x] A pay with amount 0, a decline with amount 50, a decision of `maybe`, an empty section and an empty reason each return 422
- [x] Deciding `HW-1001` as pay 1,598.00 gives status `decided`. `pay_claim` with 1,598.00 returns 200 and `get_claim` shows the payment. Paying again returns 409
- [x] `pay_claim` with an amount different from the decided amount returns 422 and records nothing
- [x] A pay of exactly 2,000.00 gives `decided` and can be paid without sign-off
- [x] Walked through with the API: deciding `HW-1006` as pay 3,150.00 gives `waiting_for_sign_off`. `pay_claim` with 3,150.00 returns 403 with "A payment over $2,000.00 needs a supervisor's sign-off", and `get_claim` shows no payment
- [x] `sign_off_claim` with `OF-99` returns 404, and with `OF-01`, a claims officer, returns 403. On a claim that isn't waiting for sign-off it returns 409. With `OF-03` it returns status `decided` and a payment of 3,150.00 signed off by Dana Whitaker, and `pay_claim` afterwards returns 409
- [x] Declined and referred claims are `decided`, and `pay_claim` on them returns 409
- [x] `git grep -n --untracked 2000 -- 'backend/*.py' ':!backend/tests'` finds nothing
- [x] The OpenAPI test from phase 2 passes with the new operations
- [x] `npm run check` passes

## Phase 4: The Herdwatch Agent

Write `backend/instructions.md` and add `get_instructions`. Replace the hello-world tool with the five claim tools. Build `run()` so it records steps as they happen. Add `uv run -m agent <claim_id>`.

- [x] `curl.exe -s localhost:8000/api/instructions` returns the instructions followed by the program rules, including `## 5. Reductions`
- [x] A pytest test checks that the agent's tools are exactly `get_case_file`, `get_price_table`, `record_decision` and `pay_claim`, each named after a backend operation
- [x] Stub model test: a model that records every message it receives works all 25 claims, and no message contains any ranch's owner name, ranch name, email or phone
- [x] A stub model test checks that the system prompt the model receives is the text from `get_instructions`
- [x] Stub model test, within the limit: the stub calls `get_case_file`, `get_price_table`, `record_decision` (pay, 1,598.00) and `pay_claim` (1,598.00), then replies. `HW-1001` is `decided`, paid 1,598.00, carries the thread id, and has its steps recorded in order: tool calls, tool results and the final message
- [x] Stub model test, over the limit: the stub decides `HW-1006` as pay 3,150.00 and calls `pay_claim`. The refusal reaches the model as a tool message that mentions sign-off, the run finishes, and the claim is `waiting_for_sign_off` with no payment
- [x] Stub model tests for a decline and a referral: both claims are `decided` with no payment
- [x] `git grep -n --untracked "data/" -- agent` finds nothing: the agent reads nothing from disk
- [x] Live: on a fresh database with `npm run dev` running, `uv run -m agent HW-1001` prints a reply of two or three sentences
- [x] Live: `curl.exe -s localhost:8000/api/claims/HW-1001` then shows `pay`, amount 1598.0, a section naming section 4, a reason of two or three sentences, and a payment of 1598.0. By the program rules, the calf weighed 470 lb at the fall price of $3.40, and the ranch had fencing on file in Alder County
- [x] Live: `curl.exe -s localhost:8000/api/claims/HW-1001/steps` lists the calls to `get_case_file`, `get_price_table`, `record_decision` and `pay_claim`, with their results, and no step contains "Copper Creek Ranch" or "Dale Hartwell"
- [x] Live: `uv run -m agent HW-1006` leaves the claim `waiting_for_sign_off` with no payment. By the program rules, the 1,750 lb bull at $1.80 comes to $3,150.00
- [x] `npm run check` passes

## Phase 5: Dashboard: the queue, a claim and the instructions

Replace the health page with the three pages, the header and the plain styling. `e2e/health.spec.ts` gives way to tests of the new pages.

- [x] vitest covers the queue, the claim page, the instructions page and money formatting (`1598` shows as `$1,598.00`) against a stubbed `fetch`
- [x] e2e: the queue lists 25 claims. Clicking `HW-1001` opens `/claims/HW-1001` with the rancher's report. The header link opens the instructions
- [x] Browser, `/`: 25 rows in id order, with id, ranch, county, species and head count, predator, discovered date and status. Status counts show Waiting 25
- [x] Browser, `/claims/HW-1002`: the rancher's report, the animal claimed, the investigation by Luis Benally with its rating and notes, the vet's findings by Dr. Amos Reed, and the ranch: Bar T Ranch in Basin, with its prevention measures, herds and earlier claims
- [x] Browser, `/instructions`: the instructions and the program rules, with no text box, input or edit button in the snapshot
- [x] Browser, `/claims/HW-9999` shows "Claim not found"
- [x] Browser, with `browser_evaluate`: ids and amounts use a monospace font, and the page background changes after `browser_emulate_media` switches to dark
- [x] Browser: `browser_console_messages` shows no errors on any page, apart from the 404 for the missing claim on the not-found page
- [x] `npm run check` passes

## Phase 6: Dashboard: the agent at work, and sign-off

Add the agent's steps to the claim page, the decision panel with payment status, the sign-off form, and the two-second refresh.

- [x] vitest covers the step list, the refresh while a claim is in progress (with fake timers), the decision panel in each state, and the sign-off form, including an error from the backend
- [x] e2e, agent at work: the test starts `HW-1003` and records steps through the API. Without a reload, the page shows In progress and each step. After the test records a pay decision of 900.00 and a payment, the page shows Decided, Pay and "Paid $900.00", again without a reload
- [x] e2e, sign-off: the test starts `HW-1006` and decides it as pay 3,150.00 through the API, and a payment attempt returns 403. The page shows Waiting for sign-off. Choosing Dana Whitaker and pressing "Sign off" shows Decided and "Paid $3,150.00, signed off by Dana Whitaker"
- [x] Browser: tool calls show the tool name and its inputs, tool results are folded and open on click, and the agent's messages show in full
- [x] Browser, with `browser_evaluate`: each state and decision label has its own background color
- [x] Live, in the browser: on a fresh database, open `/claims/HW-1001` and run `uv run -m agent HW-1001`. Snapshots taken during the run show steps appearing while the claim is In progress, and the page ends on Decided with the decision, amount, section and reason
- [x] `npm run check` passes

## Phase 7: Working the queue

Make `uv run -m agent` work every waiting claim in id order. It prints one line per claim, then a count of each decision. If one claim fails, it reports the error and moves on to the next. Update `docs/STATUS.md` to describe the pilot and how to run it.

- [x] Stub model test: the queue run works each waiting claim once, skips claims that aren't waiting, and prints one line per claim, like `HW-1001  pay  $1,598.00`
- [x] Stub model test: a claim whose run fails is reported, and the run goes on to the next claim
- [x] Live: on a fresh database with `npm run dev` running, `uv run -m agent` works all 25 claims and prints 25 lines and the counts
- [x] Live: afterwards, `curl.exe -s localhost:8000/api/claims` shows no claim `waiting` or `in_progress`
- [x] Live: every decision has a section and a reason of two or three sentences
- [x] Live: every pay or partly pay over $2,000 is `waiting_for_sign_off` with no payment. Every other pay or partly pay is paid exactly its amount. Declines and referrals have an amount of 0 and no payment
- [x] Live, in the browser: the queue shows the counts by state after the run. Signing off one held claim as Dana Whitaker moves it to Decided and paid
- [x] `docs/STATUS.md` describes what's built, how to seed, run and work the queue, and the decision counts from the live run
- [x] `npm run check` passes

## Not in this plan

- Scoring the agent against the officers' decisions in `data/evals/`. That comes as its own step, since the process says not to open `data/evals/` unless asked.
- The officers' handbook, the predator sightings, sign-in, real payments and letters to ranchers, as `SPEC.md` says.
- The prompt injection claim in `data/security/`, which is kept apart for security testing.
- Brand styling, which waits for `docs/BRAND.md`.
- Recovering a claim whose run fails partway. For now it stays in progress, and the queue run reports it.
- Starting the agent from the dashboard. The queue is worked from the command line, and the dashboard shows the work as it happens.
