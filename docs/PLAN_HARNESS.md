# Plan: the agent's harness

This plan builds `docs/HARNESS.md` on top of the pilot (`docs/STATUS.md`). The UnderCover Agent becomes two agents working together. The **queue agent** works every waiting claim in one run, plans the run as a to-do list and hands each claim to a **claim agent**. Each claim agent starts fresh, looks up only the sections of the policy wording and the claims manual it needs, decides the claim and reports back in one line. A harness of LangChain middleware and backend rules puts failures right without anyone stepping in.

## The approach

**The harness is LangChain's own middleware plus our backend, not a new framework.** `create_agent` already takes middleware, small hooks that wrap each model call or tool call. We use three that ship with LangChain (retry a failed model call, retry a failed tool call, cap the model calls) and write one of our own (the check for missed claims). Deep Agents in Lab 2 bundles similar pieces, but the brief asks us to build them into our own agent. The rules that must never be broken stay in the backend, as in the pilot: a claim is started, decided and paid at most once, whatever the agent does.

**Two agents.**

| | Queue agent | Claim agent |
|---|---|---|
| Job | Plan the run, hand out claims, retry failures, check for missed claims, write the summary | Decide one claim |
| Tools | `list_waiting_claims`, `write_todos`, `work_claims` | `read_sections`, `record_decision`, `pay_claim` |
| Starts with | The queue instructions and the run's cap | The claim instructions and the claim's file |
| Middleware | Model retry, model call limit, missed-claims check | Model retry, tool retry, model call limit |
| Lives for | One run | One claim, then thrown away |

**One run works the whole queue.** `run_queue(cap)` registers a run with the backend, then starts the queue agent. The agent lists the waiting claims, chooses the order (the instructions say oldest submitted first, since the filing window and the customer's wait both run from submission), writes its to-do list and hands claims to `work_claims`. The cap is enforced in code, not left to the model. `work_claims` refuses any claim that would take the run past its cap, so a trial capped at five claims touches five claims at most, and the rest stay waiting. A retry of a claim the run has already tried does not count against the cap. `uv run -m agent` works the whole queue, `uv run -m agent --cap 5` caps the run, and `uv run -m agent CLM-1001` runs one named claim through a claim agent directly, as the dashboard's Run agent button does.

**A fresh helper for each claim.** `work_claims(claim_ids)` starts a new claim agent for each claim, with its own thread id and an empty conversation. The claim agent records every step on its claim exactly as the pilot's agent does, so the claim page's activity is unchanged. When it finishes, the harness reads the claim back from the backend and builds the one-line report itself, such as `CLM-1001: approve $420.00, paid` or `CLM-1004: failed (model timeout), back in the queue for one more try`. Building the line from the backend's record, rather than asking the model to write it, means the report is always accurate and costs no tokens. The queue agent's conversation grows by about 30 tokens per claim, instead of the 4,000 or so a claim's whole working would add.

**A to-do list we can watch.** `write_todos(items)` is our own tool, not LangChain's `TodoListMiddleware`, for two reasons: the brief needs four states (to do, in progress, done, left for a handler) where LangChain's has three, and the list has to live in the backend so the dashboard can show it. Each item has a task, a status and the claim id it is about (or none, for items such as "Check for missed claims"). The queue agent writes the plan, and the harness ticks claim items as the work happens: in progress when a claim agent starts, done when the claim is decided (approved, declined or referred), back to to do after a first failure, and left for a handler after a second. If the model later rewrites the list, the harness keeps its own status for every claim it has worked, so a stale rewrite cannot undo a tick. Each change is saved to the run in the backend, and the queue page shows it.

**Failures are put right automatically.** Each kind of failure has one place that handles it:

| What goes wrong | What handles it |
|---|---|
| A model call times out or the provider returns an error | `ModelRetryMiddleware`: two more tries with backoff. Model calls have a 60-second timeout |
| A call to the backend fails on the network or with a 5xx | `ToolRetryMiddleware`: two more tries, then the error goes to the model as the tool's result so it can carry on |
| The backend refuses something (4xx) | As in the pilot, the refusal goes to the model as the tool's result |
| A claim agent goes round in circles | `ModelCallLimitMiddleware`: at most 12 model calls per claim, then the attempt fails |
| A claim agent fails, or ends without a decision | The harness calls the backend's `fail_claim`, which counts the failure: the claim goes back to `waiting` after the first and to a new state, `needs_handler` ("Left for a handler"), after the second. The rule lives in the backend, so it holds however the agent is run |
| One claim fails | `work_claims` catches it per claim, so the other claims and the run carry on |
| The queue agent stops early | The missed-claims check below |
| The backend restarts mid-run | As in the pilot, claims left in progress go back to `waiting` on startup, without counting as a failure |

No claim is ever decided or paid twice, because the backend refuses it: `start_claim` becomes one conditional update (`UPDATE ... WHERE status = 'waiting'`), so two workers can never both start the same claim; a second decision or payment on a claim returns 409, including when two arrive at the same instant (the database's unique key catches the race and we return 409 rather than a 500). That makes every retry safe. A retried `record_decision` or `pay_claim` that had in fact gone through is simply refused.

**The check for missed claims.** Our middleware runs after each model call. When the queue agent replies without calling a tool, meaning it is about to finish, the check asks the backend for waiting claims the run should still work: any it tried once that are back in the queue, and, if the run is under its cap, any others still waiting. If there are some, it adds a message naming them and sends the agent back to work instead of letting it finish. After two such nudges it lets the run finish, so a confused model cannot loop forever. This is code, not a request in the instructions, so it happens every time.

**The claims manual, looked up the way a handler would.** The brief and our customer's note ask for an index that cuts the tokens sent. The design:

1. *An index of sections.* On startup the backend splits `policy_wording.md` and `claims_manual.md` at their `##` headings. A paragraph that opens with a bold title, such as **Wild animals.**, becomes an entry of its own, which splits the manual's 1,200-token interpretation notes into 12 notes of about 100 tokens each (and the add-ons, the three decisions and the worked examples the same way). Ids follow the documents' own numbering: `W5` is wording section 5, `M7.4` is the manual's fourth interpretation note. That gives 49 entries, each with an id, a title and a size in tokens; the whole list of contents is about 300 tokens.
2. *Cross-referencing the claim, the customer and the company.* The backend builds a claim file, one call that holds everything the claim agent needs to start: the claim, the policy with its plan and add-ons, the customer's history (no contact details), a few facts worked out from the records, and the index with the sections suggested for this claim marked. The facts are arithmetic that small models get wrong and that otherwise needs whole sections to be read: days from incident to filing against the 90-day window in `company.json`, and which of the customer's claims were filed in the 12 months before this one. (A planned third fact, whether the incident falls inside the trip dates, was dropped in the build: a cancellation's incident comes before the trip by its nature, so a yes or no would mislead the agent. It compares the dates itself.) The suggestions come from the claim's data: the benefit's wording section for its claim type, the manual's documents table and payout rules, the general exclusions, the add-on notes for the policy's add-ons, the repeat-claims section when the history shows this is a third claim in 12 months, and the meals section on a Trip Delay. They are suggestions: the agent reads what it judges it needs, and can read any section in the index.
3. *Reading.* `read_sections(section_ids)` takes several ids in one call and returns their text. It is bound to the run's claim, like the write tools, and the backend records each read against the claim and the thread. The claim page lists what the agent read on its latest run.

The facts and suggestions are look-ups, not decisions. The agent still decides from the text of the wording and the manual.

**Instructions.** `backend/instructions.md` becomes `backend/instructions/queue.md` (running the queue) and `backend/instructions/claim.md` (working a claim). The claim instructions are rewritten from the wording and the manual: the manual's working order (section 4), the three decisions and when to refer (section 2, section 5 for a missing document, section 8 for a story that does not match its documents, section 9 for a third claim), and which sections to read for what. They stay short and point to sections rather than repeating them, so the rules live in one place. I will not open `data/evals/`. `get_instructions` returns both texts and the Instructions page shows both.

**The model.** `deepseek/deepseek-v4.1-flash` with low reasoning effort becomes the default; `MODEL_NAME` still overrides it.

## Speed and efficiency

The brief asks for this to be covered in the plan, so here it is in one place. The figures come from measuring the documents (about four characters to a token). They are estimates, and Phase 6 measures the real ones.

**Tokens per claim.** Every model call re-sends the conversation so far, so what matters is how big the conversation is and how many calls it takes.

| | Pilot (wording only) | Pilot's approach with the manual added | Harness |
|---|---|---|---|
| Documents in the conversation | 1,900 (whole wording) | 6,000 (whole wording and manual) | about 1,400 (the sections read) |
| Model calls per claim | 5 | 5 | 4 |
| Input tokens per claim | about 16,000 | about 28,500 | about 15,000 |

So the claim agent reads the manual as well as the wording for less than the pilot spent on the wording alone, and about half what handing it both documents would cost. The savings come from:

- **Reading sections, not documents.** Typically the benefit's section, the documents table, the payout rules and one or two notes.
- **The claim file in the first message.** The pilot spent two model calls fetching the claim and then the policy, history and wording. The claim agent starts with the file, so its calls are: read sections, record the decision, pay, reply.
- **Three tools instead of six.** Tool descriptions are sent with every call.
- **A stable prefix for prompt caching.** The instructions and tool descriptions come first and are the same for every claim, with nothing that changes (no dates or ids) in them. Each later call starts with the previous one's conversation. DeepSeek on OpenRouter caches repeated prompt prefixes automatically and charges less for them, so most input tokens after the first call are cache hits.
- **A queue agent that stays small.** One-line reports and harness-ticked to-do items keep its conversation to a few thousand tokens for the whole run.

**Speed.**

- **Five claims at a time.** `work_claims` runs up to five claim agents in parallel (a constant, `PARALLEL_CLAIMS = 5`), so a five-claim trial runs in one wave. Paid DeepSeek on OpenRouter allows far more requests than that, and retries with backoff absorb any 429s. The parallelism is in our code, so it does not depend on the model making parallel tool calls.
- **Fewer calls in a row.** Four calls per claim instead of five, and the queue agent ticks no items itself. A five-claim run is about 9 model calls end to end (four for the claims, all five at once, and about five for the queue agent), against 25 one after another in the pilot.
- **Low reasoning effort** on DeepSeek V4.1 Flash, as the brief asks.
- **SQLite in WAL mode**, so the dashboard's polling and five claim agents writing steps do not block each other.

**Measuring it.** The harness adds up each claim agent's model calls and tokens from the model's usage data. The CLI prints them on each claim's line and as totals at the end, and records them as the last step on the claim.

## The API

New and changed operations. Every one keeps an `operation_id`, a one-line docstring and no optional inputs (a field that may be null is still required).

| Method and path | `operation_id` | Change |
|---|---|---|
| `POST /api/claims/{claim_id}/fail` | `fail_claim` | New, replaces `release_claim`. Body `{thread_id, reason}`. Records the reason as a step and counts the failure: `waiting` after the first, `needs_handler` after the second. 409 unless in progress with no decision |
| `POST /api/claims/{claim_id}/start` | `start_claim` | One conditional update, so it is safe in parallel |
| `GET /api/claims/{claim_id}/file` | `get_claim_file` | New. The claim, policy with plan and add-ons, history, facts, and the section index with suggestions marked |
| `POST /api/claims/{claim_id}/sections` | `read_sections` | New. Body `{thread_id, section_ids}`. Returns the sections' text and records the read. 404 for an unknown id |
| `GET /api/claims/{claim_id}` | `get_claim` | Adds `failures` and `sections_read` (id, title and thread of each read) |
| `POST /api/runs` | `start_run` | New. Body `{cap}`, at least 1. Records a run and returns it; used by the runner |
| `POST /api/runs/queue` | `run_queue` | New. Body `{cap}`. Starts the queue agent in the background, as `run_agent` does for one claim; 409 while a run is going |
| `GET /api/runs/latest` | `get_latest_run` | New. The latest run, or null |
| `PUT /api/runs/{run_id}/todos` | `update_todos` | New. Replaces the run's to-do list |
| `POST /api/runs/{run_id}/finish` | `finish_run` | New. Body `{status, summary}`, status `finished` or `failed` |
| `GET /api/instructions` | `get_instructions` | Returns `{queue, claim}` |

New tables: `runs` (run id, cap, status, to-do list as JSON, summary, started and finished times) and `reads` (claim id, thread id, section id, time). `claims` gains a `failures` count.

## Decisions agreed

Agreed with our forward deployed engineer before the build.

1. **"Left for a handler" is a fifth claim state**, `needs_handler`, shown in Raspberry (the brand's alert color, white text). Marigold, the brand's yellow, already marks "In progress". There is no button to put such a claim back in the queue; reseeding does that.
2. **Referred claims count as done** on the to-do list, since the agent decided them. "Left for a handler" means the agent could not finish the claim.
3. **Queue runs start from the command line or from a "Run the queue" button** on the queue page, with a field for the cap (the number of waiting claims by default). The button runs the queue agent in the backend, as Run agent does for one claim, and is disabled while a run is going. The Run agent button on a waiting claim still runs that one claim.
4. **Five claims at a time.**
5. **The claim file includes worked-out facts** (filing days, claims in the last 12 months), kept to plain date arithmetic.

## How each phase ends

As `docs/PROCESS.md` says: tests with the code, every criterion checked, criteria ticked here, `docs/STATUS.md` updated and a commit through the pre-commit hook. Tests never call a model; they use stub models, as the pilot's do.

---

## Phase 1: The backend for long runs

Build `fail_claim` in place of `release_claim`, the `failures` count and the `needs_handler` state; make `start_claim` a single conditional update; turn a duplicate decision or payment that races past the check into a 409; switch SQLite to WAL mode. Add the `runs` table with `start_run`, `get_latest_run`, `update_todos` and `finish_run`. Move the instructions to `backend/instructions/queue.md` and `claim.md` (first drafts; Phase 3 and 4 finish them) and return both from `get_instructions`.

**Why first:** the retry rule and the "never twice" guarantees are what make every later retry safe, and they can be tested in full without a model.

Success criteria:

- [x] `fail_claim` on an in-progress claim with no decision moves it to `waiting` with `failures` 1 and records the reason as an `error` step; a second start and failure moves it to `needs_handler` with `failures` 2
- [x] `fail_claim` on a decided claim, or one not in progress, returns 409; `start_claim` on a `needs_handler` claim returns 409
- [x] Ten threads calling `start_claim` on the same waiting claim at once: exactly one succeeds and nine get 409
- [x] Two threads recording a decision on the same in-progress claim at once: one succeeds and the other gets 409, never 500; the same for two payments
- [x] Startup still returns claims left `in_progress` to `waiting` without adding a failure, and marks any run left `running` as `failed`, since runs in the backend do not survive a restart
- [x] `POST /api/runs` with `{"cap": 5}` returns a run with an id, cap 5, status `running` and an empty to-do list; a cap of 0 returns 422
- [x] `PUT /api/runs/{id}/todos` stores items with a task, one of the four statuses and a claim id or null; `GET /api/runs/latest` returns them; an unknown status returns 422
- [x] `finish_run` stores the status and summary; `GET /api/runs/latest` returns null on a fresh database
- [x] `GET /api/instructions` returns `queue` and `claim` texts matching the two files
- [x] The OpenAPI test still passes for every operation: an `operation_id`, a description, no optional inputs
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 2: The document index and the claim file

Parse the wording and the manual into the section index at startup, build `get_claim_file` with its facts and suggestions, and build `read_sections` with the `reads` table and `sections_read` on `get_claim`. Update `docs/SPEC.md`: the manual moves out of "Not for now", decisions follow the manual as well as the wording, and the queue gains "left for a handler".

**Why now:** the claim agent in Phase 3 is built around the claim file and `read_sections`, so they come first.

Success criteria:

- [x] The index has every `##` section of both documents (12 in the wording, 14 in the manual) plus their bold-titled entries, including `M7.4` "Wild animals", `M6.1` "Worked example 1" and `W8.3` "Electronics Plus"; each entry has an id, a document, a title and a size in tokens
- [x] Read back to back, the index's text holds every word of both documents (nothing is lost in the split)
- [x] `GET /api/claims/CLM-1001/file` returns the claim, the Premium policy with its plan, the history with CLM-0412 and no contact details, facts showing 6 days to file against the 90-day window and no earlier claims in 12 months, and the index with `W3`, `M5`, `M6` and `M10` marked as suggested
- [x] A test with a customer whose history has two claims filed in the 12 months before the claim marks `M9` as suggested and shows the count as 2; a policy with Electronics Plus marks `W8.3`
- [x] The claim file for an average claim is under 2,000 tokens (measured in a test as characters / 4)
- [x] `POST /api/claims/CLM-1001/sections` with `["W3", "M7.8"]` returns both sections' text and records two reads; `get_claim` then lists them in `sections_read` with their titles and thread id
- [x] An unknown section id returns 404 and records nothing
- [x] The backend still never reads `data/evals/`, `data/security/` or `data/knowledge.json` (the existing test is extended to cover the new code)
- [x] `docs/SPEC.md` describes the manual as part of how claims are decided and lists the five claim states
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 3: The claim agent

Rebuild the per-claim agent as the claim agent: `run_claim(claim_id, thread_id, llm)` starts the claim, fetches the claim file and the claim instructions, and runs `create_agent` with three tools (`read_sections`, `record_decision`, `pay_claim`, all bound to the claim) and the middleware: `ModelRetryMiddleware` (2 retries), `ToolRetryMiddleware` (2 retries on network errors and 5xx), `ModelCallLimitMiddleware` (12 calls). The claim file is the first message, after the instructions, so the prefix stays the same for every claim. Every step is recorded on the claim as before. On an error or no decision it calls `fail_claim` with the reason. It returns a report: the one-line outcome built from the backend's record, the model calls and the tokens used, which are also recorded as the last step. The default model becomes `deepseek/deepseek-v4.1-flash` with low reasoning effort and a 60-second timeout. Finish `backend/instructions/claim.md` from the wording and the manual. The dashboard's `run_agent` and `uv run -m agent CLM-1001` call `run_claim`.

**Why this way:** a claim agent that knows nothing but its one claim is simple to test on its own, and the queue agent in Phase 4 only has to call it.

Success criteria:

- [x] The claim agent's tools are exactly `read_sections`, `record_decision` and `pay_claim`, none of which takes a claim id
- [x] With a stub model, a run on CLM-1001 reads `W3` and `M5`, approves $420.00 and pays; the claim ends `decided` and paid, the steps and the reads are recorded on it, and the report reads `CLM-1001: approve $420.00, paid`
- [x] With a stub model that approves $2,400.00 on CLM-1003 and pays, the payment is refused and the report says it is held for sign-off
- [x] With a stub model that fails on its first call and works on the second, the retry middleware recovers and the claim is decided
- [x] With a stub model that always raises, the claim goes back to `waiting` with `failures` 1 and an error step giving the reason
- [x] With a stub model that ends without a decision, the claim goes back to `waiting` with a step saying so
- [x] With a stub model that calls `read_sections` over and over, the call limit stops it after 12 calls and the attempt counts as a failure
- [x] With a stub backend that returns a 503 once on `read_sections`, the tool retry recovers
- [x] The report's model call and token counts match the stub's usage data
- [x] A decision and its payment asked for in the same turn run in that order (added in the build: the live model asks for both at once, which saves a model call, and LangGraph would otherwise run them at the same time)
- [x] The default model is `deepseek/deepseek-v4.1-flash`; with `MODEL_NAME` set, that model is used
- [x] `backend/instructions/claim.md` names the manual's rules on missing documents, mismatched documents and third claims, and says which sections to read; it was written without opening `data/evals/`
- [x] After `uv run -m backend.seed`, with the backend running, `uv run -m agent CLM-1001` on the real model records a decision with a reason, a calculation and a section, reads sections rather than whole documents, and prints its model calls and tokens (one live claim)
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 4: The queue agent

Build `run_queue(cap, queue_llm, claim_llm)`: it calls `start_run`, then runs the queue agent with `list_waiting_claims` (each waiting claim's id, type, amount, submitted date and summary), `write_todos` and `work_claims`, plus `ModelRetryMiddleware`, `ModelCallLimitMiddleware` and the missed-claims check. `work_claims` enforces the cap, runs up to five claim agents in parallel, ticks the to-do list, catches each claim's failure and returns a line per claim. The queue agent's final reply is saved as the run's summary with `finish_run`; if the queue agent itself fails, the run is finished as `failed` with the reason. Add `run_queue` to the backend, which starts the queue agent in the background for the dashboard's button. Finish `backend/instructions/queue.md`. The CLI becomes `uv run -m agent` (the whole queue), `uv run -m agent --cap 5` and `uv run -m agent CLM-1001`, printing each claim's line with its tokens and the totals.

**Why this way:** everything that must happen every time (the cap, the retries' bookkeeping, the to-do ticks, the missed-claims check) is code around the model. The model is left the work that needs judgment: the order, the plan and the summary.

Success criteria, all with stub models:

- [x] **The to-do list is stored:** a run's `write_todos` list appears in `GET /api/runs/latest`, and the claim items move to in progress and then done as the claim agents work
- [x] A rewrite of the list with stale statuses keeps the harness's status for claims already worked
- [x] **The cap:** in a run capped at 2, the stub asks `work_claims` for three claims; two are worked, the third is refused with a line saying so and stays `waiting`, and every other claim stays `waiting`
- [x] **A failed claim does not stop the run:** with three claims where the middle claim's agent raises, the other two are decided and the run finishes with a summary
- [x] **A failed claim goes back and is tried again:** a claim whose agent fails once and then succeeds ends decided, with `failures` 1, and counts once against the cap
- [x] **A claim that fails twice is left for a handler:** it ends `needs_handler`, its to-do item says left for a handler, and the run carries on
- [x] **The check for missed claims:** a stub that tries to finish after working one claim of a cap of 3 is sent back with a message naming the waiting claims, and then works them; a stub that ignores two nudges is allowed to finish
- [x] Claims run in parallel: with five stub claim agents that each wait on a shared barrier, all five finish (which they could not do one at a time), and never more than five run at once
- [x] `POST /api/runs/queue` starts `run_queue` in the background with the cap (tested with the runner stubbed) and returns 409 while a run is going
- [x] No claim is started twice in a run, even when the stub asks for the same claim in two calls
- [x] The queue agent's tools are exactly `list_waiting_claims`, `write_todos` and `work_claims`; it has no tool that decides or pays
- [x] The run's summary is saved; a queue agent that raises leaves the run `failed` with the reason and no claim `in_progress`
- [x] `uv run -m agent --cap 0` and `--cap x` print a usage message
- [x] `npm run check:python` passes with coverage of 80% or more

## Phase 5: The dashboard

On the queue page, add a "Run the queue" button with a cap field, disabled while a run is going, and the current run above the table: its state, its cap, its to-do list with each item's status (To do, In progress, Done, Left for a handler) and, once finished, its summary, refreshed with the queue. Add "Left for a handler" to the state counts and badges in Raspberry. On the claim page, add a "What the agent read" panel listing the sections read on the latest run (id and title, with the document named), and show the failure count when a claim has failed. Show the usage step plainly in the activity. The Instructions page shows "Running the queue" and "Working a claim", both read only.

Success criteria:

- [ ] vitest tests cover the Run the queue button (starts a run with the cap entered, disabled while a run is going, shows a refusal) and the run panel (no run yet, running with items in each of the four statuses, finished with a summary), the fifth state in the counts and badges, the "What the agent read" panel, the failure count and both sets of instructions, with the API mocked
- [ ] In the browser through the Playwright MCP server, a run and a to-do list set through the API show on the queue page, and changing an item's status through the API shows within a few seconds
- [ ] In the browser, a claim failed twice through the API shows "Left for a handler" in the queue and on its page
- [ ] In the browser, sections read through the API show on the claim page by title
- [ ] The new panels read well in light and dark mode
- [ ] `npm run check:ts` passes with coverage of 80% or more, strict mode and no `any`

## Phase 6: End-to-end tests, the live run and handover

Add Playwright tests driven through the API, never a model. Then the live trial the brief asks for. Update `docs/TECH_STACK.md` (the default model, the two agents and their entry points, the middleware) and `docs/STATUS.md`.

Success criteria:

- [ ] An e2e test: a run with a to-do list set up through the API shows on the queue page, and ticking an item through the API shows it done
- [ ] An e2e test: a claim failed twice through the API shows as left for a handler
- [ ] An e2e test: sections read through the API show on the claim page
- [ ] An e2e test: the Instructions page shows both sets of instructions
- [ ] The pilot's e2e tests still pass
- [ ] **The live trial:** after `uv run -m backend.seed`, with `npm run dev` running, `uv run -m agent --cap 5` on DeepSeek V4.1 Flash works five claims on its own and finishes with a summary; the other twenty stay waiting
- [ ] During the trial, in the browser, the queue page shows the to-do list filling in and being ticked off, and each worked claim's page shows its steps and the sections it read
- [ ] The trial's printed totals are recorded in `docs/STATUS.md`: model calls, tokens per claim and time for the run, set against the estimates above
- [ ] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is
- [ ] `npm run check` passes in full: ruff, pyright, pytest, Prettier, ESLint, tsc, vitest and Playwright
