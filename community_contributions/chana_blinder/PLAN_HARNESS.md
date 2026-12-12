# UnderCover Agent harness plan

This plan follows `docs/HARNESS.md` and builds on the pilot in `docs/STATUS.md`. In the pilot, our code organizes the work: the CLI loops over the queue, the runner hands the model the whole claim and the whole policy wording, and a claim that crashes partway can stay **In progress**. In the harness, the agent organizes its own work:

- A **queue agent** plans the run as a to-do list, hands each claim to a fresh **claim agent** and finishes with a summary.
- The claim agent looks up the sections of the wording and the claims manual it needs.
- The backend and a thin layer of code around both agents enforce every rule, so the agent decides what to do but can't break a rule.

## Architecture

```mermaid
flowchart LR
    CLI["uv run -m agent [--max N | CLM-ID]"] --> Queue[Queue agent]
    CLI -->|one named claim| Claim
    Queue -->|write_todos, finish_run| API[FastAPI backend]
    Queue -->|work_claim: fresh thread| Claim[Claim agent]
    Claim -->|read claim, search, read section, record decision| API
    Queue & Claim -->|model calls: timeout, retries, budget| OpenRouter
    API --> DB[(SQLite)]
    Dashboard[Dashboard] -->|current run, claims, instructions| API
```

### The backend owns runs

Every piece of agent work happens inside a **run** that the backend records, including the one-claim command. The claim's `run_id` links a claim to its run. A run can also be scoped to one named claim through `runs.claim_id`. The pilot's thread ownership, through `active_thread_id`, already guards each claim's writes. The run adds the guards that cover a whole batch:

- **Run ownership.** `start_claim` requires `run_id` and `thread_id`. It sets `claims.run_id`, and it accepts only a run whose status is `running`. A run scoped to one claim refuses every other claim with `409`. Every write from the claim agent also checks that the claim's run is still `running`. These writes are the reads, the search, the decision and the release. Once a run is `interrupted` or `finished`, nothing it started can change a claim again, even if its process is still alive.
- **The cap.** The backend counts the distinct claims whose `run_id` is this run. `start_claim` refuses a new claim with `409` once that count reaches `max_claims`. Retrying a claim already in the run doesn't add to the count. The backend enforces this, so a crashed or confused agent can't go past the cap.
- **Missed claims.** `GET /api/runs/{run_id}` returns `missed`:
  - every claim of this run that is **Waiting** again, which needs a retry
  - while the run has taken fewer claims than the cap, every other **Waiting** claim. For a run scoped to one claim, only that claim, if it is **Waiting**.

  `finish_run` refuses with `409` while `missed` is not empty or a claim of the run is **In progress**.
- **Counts for each run.** When a run finishes or is interrupted, the backend counts its claims by result and saves the counts with the summary: decided, waiting for sign-off, approved but unpaid, left for a handler, and not reached. Those numbers don't come from the model.
- **One run at a time.** `start_run` returns `409` while another run is `running` and its `last_seen_at` is recent. Every write in a run updates `last_seen_at`. A run silent for longer than `RUN_STALE_AFTER` (15 minutes) counts as dead. A new run then marks it `interrupted` and releases its in-progress claims. The 15 minutes is well above the longest silent stretch, which is one model call at about 5 minutes (see Budgets).
- **Reseeding.** `uv run -m backend.reseed` refuses, and exits `1`, while a run is `running` and not stale.

### Rules and where the code enforces them

| Rule | Where it is enforced |
| --- | --- |
| The run stops at the cap | `start_claim` counts the run's claims (above). |
| One bad claim never stops the run | `work_claim` sorts each outcome into one of four kinds and returns one line; see "What `work_claim` reports" below. Only an error that means the run itself is gone ends the queue agent: the run is no longer `running`, the run's budget is spent, or the backend can't be reached. |
| A failed claim is tried again | A failure releases the claim to **Waiting**. The run's `missed` list includes it, and `finish_run` and `FinishCheck` send the agent back to it. |
| A claim that fails twice is left for a handler | `release` increments `failed_attempts`. At 2 the claim moves to the new status `needs_handler` ("Left for a handler"). `start` accepts only **Waiting** claims, and `missed` leaves it out. |
| No claim is decided or paid twice | This is already held by the primary keys on `decisions` and `payments`, the idempotent `pay`, and a `start` that accepts only **Waiting** claims. A payment failure after the decision keeps the decision and does not release the claim. |
| No missed claims | `finish_run` in the backend refuses (above). `FinishCheck`, an `after_model` middleware on the queue agent, catches a reply with no tool calls while the run is unfinished. It adds a message listing the `missed` claims and sends the agent back to the model. A model-call limit bounds the loop. If the call limit or the run budget is reached while `finish_run` would still refuse, the CLI never bypasses it. It calls `interrupt_run` with a fallback summary that the code writes: why the run stopped, the backend's counts and the claims not reached. |
| Decisions rest on what was read | `record_decision` returns `409` unless this thread has read the claim and has read the cited policy wording section. The backend checks the thread's activity. |
| The to-do list matches reality | `write_todos` checks every item that names a claim against the backend (see Phase 4). `finish_run` refuses while an item is `pending` or `in_progress`. |
| A hang or provider error ends in a failure | Each model has a `timeout` and `max_retries`, with no second layer of retries. The claim attempt budget and `ModelCallLimitMiddleware` bound each claim, and the run budget bounds the queue. |
| A stopped or crashed run never leaves a claim stuck | The CLI's `try/finally` calls `interrupt_run` on any exit, including Ctrl-C. A run killed outright is recovered by the next `start_run` once it is stale. |
| Parallel tool calls are safe | All the queue agent's tools share one lock for the run, so their bodies run one at a time. The lock covers `list_waiting_claims`, `write_todos`, `work_claim` and `finish_run`. The backend checks in the rows above still hold whatever order the calls take. |

### What `work_claim` reports

`work_claim` returns one line and never raises, except in the cases where the run itself has ended (in the table above).

| Outcome | What it means | Release? | Counts as a failure? | Example line |
| --- | --- | --- | --- | --- |
| Refused | `start` returned `404` or `409`: an unknown ID, a claim that isn't waiting, or the cap reached | No | No | `CLM-1004: not started, already decided` |
| Failed before a decision | The model raised, timed out, ran out of budget, hit its call limit or finished without a decision | Yes, with the reason as its detail | Yes | `CLM-1007: failed (timeout), back in the queue` or `…, left for a handler` |
| Decided | The decision is saved | No | No | `CLM-1001: approve, $420.00 (paid)` |
| Decided, payment failed | The decision is saved and the payment didn't go through | No | No | `CLM-1002: approve, $640.00 (payment failed, decision kept)` |

### Budgets

The model calls, the claim attempt and the run are bounded at three levels, and each level states its worst case:

| Level | Limit | Worst case |
| --- | --- | --- |
| One model call | `ChatOpenAI(timeout=90, max_retries=2)`. No `ModelRetryMiddleware`, because stacking it on the client's own retries would multiply them (3 × 3). | About 5 minutes, at 3 tries of 90 seconds with backoff |
| One claim attempt | `CLAIM_ATTEMPT_BUDGET` of 5 minutes on the wall clock, checked by a `before_model` middleware, and `ModelCallLimitMiddleware(run_limit=20, exit_behavior="error")`. Running out of budget raises, and the attempt counts as a failure. `recursion_limit` is set to `6 × (20 + 1)`, so the call limit is always the one reached first. Each middleware hook is a graph step of its own, so a round of one model call and its tools takes up to 6 steps. The first draft's `2 × 20 + 5` was too low; a test caught it. The pilot's 16 is too low for a claim agent that reads several sections. | About 10 minutes: the budget plus one model call already running |
| One run | `runs.deadline_at` is set by the backend to the start time plus 10 minutes, plus 20 minutes for each claim allowed by `max_claims`. After the deadline, `start_claim` refuses every claim, including retries, with `409` "run budget spent". The completion check doesn't change, so a run with claims still missed can't finish. It is interrupted with the fallback summary. The queue agent's model-call limit is `4 × max_claims + 10`. | The deadline, plus one claim attempt and one model call |

The middleware and the backend each take an injectable clock, so the tests can run out a budget without waiting.

### Decisions taken in this plan

Q1 to Q5, the new entry point and the replacement of the migration test were approved by the student before implementation.

- **Interrupted attempts (Q1).** An attempt that ends because the run was interrupted or recovered does not count toward the two failures. Only the claim agent's own errors count: an exception, a timeout, a spent budget, the call limit or finishing without a decision.
- **Referrals in the to-do list (Q2).** A referral is a decision, so its to-do item is `completed`. `left_for_handler` means a claim that failed twice.
- **One run at a time (Q3).** This covers the one-claim command too, which opens a run scoped to its claim.
- **The cap (Q4).** A claim left for a handler still counts toward the cap: "capped at five" means five claims taken.
- **Reads before a decision (Q5).** The decision requires a read of the claim and of the cited wording section, read by the same thread.
- **Reading is a recorded action.** The claim agent reads only through `POST` operations on its own claim, each bound to its thread. The backend returns the content and records the event in the same transaction, so a read can't happen without its record, and the model can't fake one. The dashboard keeps using `GET /api/claims/{claim_id}`. This replaces the pilot's separate `record_claim_activity` call.
- **Our own to-do tool, not `TodoListMiddleware`.** LangChain's middleware has only three statuses and keeps the list in the agent's state. The brief needs `left_for_handler` and a list stored where the dashboard can read it. We stay inside `langchain`. `deepagents` is in `pyproject.toml` only for the labs, and using it would add another agent framework.
- **Entry points.** `run(claim_id, thread_id, run_id)` is the claim agent: it gains a `run_id`, and `docs/TECH_STACK.md` is updated to match. `run_queue(max_claims, run_id)` is the queue entry point. `uv run -m agent CLM-1001` opens a run scoped to that claim, with `max_claims` 1, and calls `run` directly, never the queue agent. It tries the claim at most twice. An unknown ID is refused by `start_run` with `404`, before any run exists. A claim that isn't **Waiting** is refused by `start_claim`, and the run then finishes with nothing worked. In no case does it start another claim.
- **The cap and "no optional inputs".** `POST /api/runs` requires `max_claims`, which must be at least 1. A plain `uv run -m agent` passes the number of claims waiting at the start.
- **The decision still cites a wording section.** When the manual decides the outcome, the reason sentences name the manual section, and the activity shows every section read. The decision schema stays as it is.
- **Finding sections.** The section listing includes the bold lead-ins, such as "Wild animals" under section 7 of the manual, and a keyword search covers both documents.
- **An old database is refused, not migrated.** If `initialize` finds a pilot database without the harness columns, it stops with "Database predates the harness: run `uv run -m backend.reseed`". The SQLite `CHECK` on status can't be changed with `ALTER`, and reseeding is simpler than migrating.
- **Stub models at two levels.** Tests give `run_queue` a scripted queue model and a `claim_llm(claim_id, attempt)` factory. The factory returns a scripted claim model, or one that raises on a chosen attempt.

### Regression guarantees

The pilot's guarantees stay, and their assertions stay. Some tests need new setup steps or new labels because of the brief. In those tests, only the setup steps or the labels change, never what is checked.

| Pilot test | Guarantee | Allowed change |
| --- | --- | --- |
| `test_seed_queue_and_detail`, `test_reopening_preserves_database`, `test_health`, `test_handlers_and_operation_contract` | The seed, detail, persistence and operation contract | Only new fields and operations are added to what is checked |
| `test_thread_ownership_and_release` | Only the owning thread decides or releases | The setup also opens a run, and `release` takes a `reason` |
| `test_invalid_decision_inputs`, `test_payment_boundary` (99999, 100000 and 100001 cents), `test_payment_requires_approval` | Decision validation, sign-off above $1,000 and payment checks | The shared setup helper opens a run and reads the claim and the cited section before deciding |
| `test_run_fetches_context_and_pays`, `test_dispositions`, `test_bad_or_missing_decision_releases_claim`, `test_model_failure_releases_claim`, `test_payment_failure_preserves_decision`, `test_cli_only_selected_claim_and_unknown` | Paying through the claim agent, the dispositions, a failure releasing the claim, a failed payment keeping the decision, the one-claim CLI | The stub claim models add the read calls. The checks that the model receives the whole wording, and that `record_decision` is its only tool, become a check that no whole document is in the first message and a check of the exact tool list. |
| `test_cli_waiting_order_continues_and_reports_empty` | One failure doesn't stop the run, and an empty queue reports no work | The scripted model becomes a queue agent. Both checks stay. |
| `test_model_settings` | Default model, low reasoning effort and the `MODEL_NAME` override | The default becomes `deepseek/deepseek-v4.1-flash` |
| `test_wording_and_api_boundaries`, `test_failed_import_rolls_back_and_seed_reads_are_allowlisted` | `data/evals/` is never served, and seed reads are allowlisted | `claims_manual.md` joins the allowlist and is served by section, as the brief asks. Every `data/evals/` check stays. |
| `test_migrates_existing_phase_one_database` | An old database is handled safely | Replaced on purpose by the "Database predates the harness" refusal test |
| All 10 tests in `App.test.tsx` and all 5 Playwright tests | The queue, the claim page, sign-off, payment recovery and the read-only instructions | Only the activity labels for the new read events, and the instructions shape, change |

In the final review, I'll go through `git diff` of each of these files and confirm that no assertion was removed or loosened. I'll name any line that changed and say why.

## Implementation phases

| Phase | Working result |
| --- | --- |
| 1. Runs, ownership, failures and reseed | The backend owns runs: the cap, budgets, missed claims, one run at a time, recovery of crashed runs, counting failures, leaving a claim for a handler and a guarded reseed. |
| 2. Documents, recorded reads and instructions | Sections and search are served, reads are recorded on the claim, decisions need the cited section to have been read, and both sets of instructions are served. `docs/SPEC.md` is updated. |
| 3. Claim agent | `run(claim_id, thread_id, run_id)` looks things up, decides within its budget and reports in one line, on the new default model. |
| 4. Queue agent and CLI | `run_queue` plans and checks its to-do list, works claims under a lock, retries failures, and finishes only when nothing is missed. The CLI handles Ctrl-C. |
| 5. Dashboard | The queue page shows the current run's to-do list and counts live. The claim page shows each read with its detail. Both sets of instructions are shown. |
| 6. End to end, live run and docs | Playwright covers the run in the browser, a live run capped at five works on the default model, and the docs describe the product. |

Before you build, work on a new branch, such as `git checkout -b chana_Blinder/day_5`. `docs/PLAN.md` links `chana_Blinder/day_3` as the Day 3 build, so leave that branch as it is. At the end of each phase, verify its criteria, tick them off here, update `docs/STATUS.md` and commit, as `docs/PROCESS.md` describes.

## Phase 1 — Runs, ownership, failures and reseed in the backend

### Goal

Make the backend the source of truth for runs, so the cap, ownership, recovery and the missed-claim check hold even when an agent misbehaves or its process dies.

### Architecture

- **Schema changes:**
  - `claims`: add `failed_attempts INTEGER NOT NULL DEFAULT 0` and `run_id TEXT REFERENCES runs`, and add `needs_handler` to the status `CHECK`
  - `claim_activity`: add `detail TEXT NOT NULL DEFAULT ''`, and `document` and `section`, which may be null
  - new table `runs`: `run_id`, `max_claims`, `status` (`running`, `finished` or `interrupted`), `summary`, `counts` (JSON), `started_at`, `last_seen_at`, `deadline_at`, `finished_at`
  - new table `run_todos`: `run_id`, `position`, `claim_id` (may be null), `content`, `status`
- **Old databases:** `initialize` refuses a database from before the harness, with the reseed message.
- **Transactions:** every change of state below happens in one `BEGIN IMMEDIATE` transaction, together with its activity event and the update of the run's `last_seen_at`.
- **Changes to the pilot's operations:**
  - `start_claim` takes `run_id` and `thread_id`. It enforces run ownership, the cap and the deadline.
  - `release_claim` takes `thread_id` and `reason`. It increments `failed_attempts` and saves the reason as the `failed` event's detail. At 2 failures the claim moves to `needs_handler`, with a `left_for_handler` event.
  - Claim summaries and details include `failed_attempts` and `run_id`.
- **New operations**, each with an `operation_id`, a one-line docstring and only required inputs:

| Route and operation ID | Required body | Successful result |
| --- | --- | --- |
| `POST /api/runs` (`start_run`) | `run_id`, `max_claims` (at least 1), `claim_id` (a claim ID or null; with a claim ID, `max_claims` must be 1) | `201` with the run. Returns `409` if a run is running and recent, or if the `run_id` exists. A stale run is first marked `interrupted`, and its claims are released without counting a failure. |
| `GET /api/runs/{run_id}` (`get_run`) | None | `200` with the run, its to-do list, the IDs of its claims and `missed` |
| `GET /api/runs/current` (`get_current_run`) | None | `200` with the latest run, or `404` before any run |
| `PUT /api/runs/{run_id}/todos` (`write_run_todos`) | `todos`: a list of `{claim_id, content, status}` | `200`. Replaces the list. The checks against the backend are added in Phase 4. Returns `409` unless the run is `running`. |
| `POST /api/runs/{run_id}/finish` (`finish_run`) | `summary` | `200` with the run `finished` and its counts. Returns `409` while claims are missed, a claim is in progress, a to-do item is `pending` or `in_progress`, or the run isn't `running`. |
| `POST /api/runs/{run_id}/interrupt` (`interrupt_run`) | `summary` | `200` with the run `interrupted`, its summary and the backend's counts. Releases its in-progress claims, without counting a failure. Repeating it returns the same run. Returns `409` on a finished run. |

- **Reseed:** `backend/reseed.py` drops every table and seeds again. It refuses while a run is running and recent.

### Success criteria

- [x] `uv run pytest -q` passes. Every pilot test in the regression table passes with only the changes that table allows.
- [x] **Failures:**
  - A first release, with reason "timeout", returns the claim to **Waiting** with `failed_attempts` 1 and a `failed` event whose detail is "timeout".
  - A second release moves it to `needs_handler`. A further `start` returns `409`.
- [x] **Run inputs:** `start_run` with `max_claims` 0 or -1, or with a field missing, returns `422`. Repeating a `run_id` returns `409`.
- [x] **Cap:**
  - With `max_claims` 2, the third distinct `start_claim` returns `409`.
  - Restarting a released claim of the same run succeeds.
  - A cap of 30 lets every waiting claim start.
- [x] **Ownership:** after `interrupt_run`, the old thread's `start`, decision and release each return `409`, and the claim it held is **Waiting** with `failed_attempts` unchanged. `start_claim` on an unknown run, a `finished` run or an `interrupted` run returns `409`.
- [x] **One run at a time and recovery:**
  - A second `start_run` while run A is running and recent returns `409`.
  - With the clock moved forward 16 minutes, it succeeds. A is now `interrupted`, its claim is **Waiting** with `failed_attempts` unchanged, and a claim waiting for sign-off is untouched.
- [x] **Deadline:** with the clock past `deadline_at`, `start_claim` returns `409` "run budget spent", for a new claim and for a retry. `finish_run` still returns `409` while claims are missed. `interrupt_run` then stores the summary and counts, and the run reads `interrupted`.
- [x] **A run scoped to one claim:**
  - `start_run` with an unknown `claim_id` returns `404`. With a `claim_id` and `max_claims` 2, it returns `422`.
  - `start_claim` on any other claim returns `409`.
  - `missed` holds only the named claim, and only while it is **Waiting**. A scoped run whose claim is already decided finishes, with nothing worked.
- [x] **Missed claims and finishing:**
  - `finish_run` returns `409` while the run has taken fewer claims than its cap and another claim is **Waiting**.
  - It returns `409` while a claim of the run is **In progress** or waiting again.
  - A second finish returns `409`.
  - A finish that succeeds stores counts that match `GET /api/claims` for the run's claims.
- [x] **Transactions:** a test that makes the event insert fail during `release` leaves the claim's status and `failed_attempts` unchanged.
- [x] **Reseed:** `uv run -m backend.reseed` refuses, and exits `1`, while a run is recent. Once the run is stale or finished, it restores 25 waiting claims with no runs, decisions or payments. A database with the pilot's schema is refused at startup with the reseed message.
- [x] `/openapi.json` lists every new or changed operation with its ID and required inputs.

## Phase 2 — Documents, recorded reads and instructions

### Goal

Let the claim agent find and read only the parts of the wording and the manual it needs. Record each read on the claim at the moment it happens. Make each decision rest on what was read.

### Architecture

- Add `claims_manual.md` to `SEED_FILES`. Parse both documents into numbered sections, with the bold lead-ins inside each section as its topics. `data/evals/` stays outside the allowlist.

| Route and operation ID | Required body | Successful result |
| --- | --- | --- |
| `GET /api/documents/{document}/sections` (`list_document_sections`) | None | `200` with the version and `[{number, title, topics}]`, for `policy_wording` or `claims_manual` |
| `POST /api/claims/{claim_id}/read` (`read_claim`) | `thread_id` | `200` with the claim's evidence, policy, plan, add-ons and history. Records `claim_read`. |
| `POST /api/claims/{claim_id}/search` (`search_documents`) | `thread_id`, `query` | `200` with up to 5 sections, best first. Records `document_searched` with the query as its detail. |
| `POST /api/claims/{claim_id}/sections` (`read_section`) | `thread_id`, `document`, `number` | `200` with the section text. Records `section_read` with the document and section, and a detail such as "Claims manual 9. Repeat claims". |

- **Checks on these routes:**
  - Each `POST` checks thread ownership and that the claim's run is `running`.
  - An unknown document or section returns `404`, and an empty query returns `422`.
  - Search counts the query words in each section, ignoring case.
- **What is removed:** `record_claim_activity`, `GET /api/policy-wording` and `policy_wording_read`.
- **Checks on `record_decision`:** it also returns `409` unless this thread has a `claim_read` event and a `section_read` event for the cited section of `policy_wording`.
- **Instructions:** `backend/instructions.py` holds `QUEUE` and `CLAIM`, served as `{queue, claim}` by `GET /api/agent-instructions`. Both are written from the policy wording and the manual, never from `data/evals/`.
- **`docs/SPEC.md`:**
  - Decisions follow the policy wording and the claims manual, and the manual leaves "Not for now".
  - The team also sees the to-do list, the run summary and "Left for a handler".

### Success criteria

- [x] `uv run pytest -q` passes the document, read, search, decision and instructions tests.
- [x] **Sections:** the claims manual lists 14 sections at version 2026.2, with "Wild animals" among the topics of section 7. The wording lists 12 sections at version 2026.1. Section 99 and document `evals` return `404`.
- [x] **Search:** `monkey` ranks manual section 7 first, and `meals without receipts` returns manual section 10. An empty query returns `422`.
- [x] **Recorded reads:** `read_section` for manual section 9 returns its text and adds exactly one `section_read` event, for document `claims_manual` and section 9. A read by a thread that doesn't own the claim, or whose run is interrupted, returns `409` and records nothing.
- [x] **Reads before a decision:** a decision from a thread that hasn't read the claim returns `409`. So does one that cites section 3 after reading only section 5. A decision from another thread that read section 3 also returns `409`. After this thread reads the claim and section 3, the same decision succeeds.
- [x] **`data/evals/` stays closed:** `/data/evals/decisions.json`, `/api/evals` and `/api/documents/evals/sections` each return `404`. The seed allowlist lists the seven pilot files plus `claims_manual.md`.
- [x] **Instructions:** `GET /api/agent-instructions` returns non-empty `queue` and `claim` texts. Neither contains a claim ID from the queue.
- [x] **`docs/SPEC.md`:** it names the claims manual under the rules and no longer lists it under "Not for now".

## Phase 3 — The claim agent

### Goal

Turn `run` into the claim agent. It starts from a clean thread, looks things up itself within its budget, records each step on the claim, and returns a result that `work_claim` can report in one line.

### Architecture

- `run(claim_id, thread_id, run_id, llm=None, clock=monotonic)` starts the claim in the run. Its first message holds only the claim ID.
- Its tools, each bound to its claim and thread, are `get_claim`, `search_documents`, `list_sections`, `read_section` and `record_decision`. They call the recorded operations from Phase 2. It has no tool to pay, sign off or touch another claim.
- **Model settings:**
  - `DEFAULT_MODEL` becomes `deepseek/deepseek-v4.1-flash` with low reasoning effort, and `MODEL_NAME` still overrides it.
  - The model and step limits are those in Budgets: `ChatOpenAI(timeout=90, max_retries=2)`, `ModelCallLimitMiddleware(run_limit=20, exit_behavior="error")`, `recursion_limit=126`, and a `ClaimBudget` `before_model` middleware with an injectable clock.
- **Outcomes:** `run` returns the claim, or raises `ClaimFailed(reason)` after releasing it. The pilot's decision check, its recovery from a lost response and its payment step stay as they are. `report(claim) -> str` gives the one-line result.

### Success criteria

- [x] `uv run pytest -q` passes the claim-agent tests on stub models.
- [x] **A normal claim:** a scripted claim agent reads the claim, searches, reads wording section 3 and manual section 10, then decides citing section 3. The activity shows those reads with their details, followed by `decided`, and the claim is paid once.
- [x] **Context:** the first message contains the claim ID and no text from either document. The system prompt equals the `claim` instructions. The tools bound to the model are exactly the five above.
- [x] **A model that ignores the rules:**
  - Deciding before any read gets the `409` as a tool result. A model that then reads and decides again succeeds.
  - A model that never reads ends at the call limit as a failure, with no decision.
  - A model that calls `record_decision` twice saves one decision, and the attempt is not counted as a failure.
- [x] **Failures each release with a reason:** a model that raises, one that times out (a stub that raises the `APITimeoutError` that `ChatOpenAI` raises once its timeout passes; a stub makes no network call, so it can't wait out the real timeout), one that runs out its budget (clock moved forward), one that hits 20 calls and one that finishes with no decision. Each counts as a failure, with a detail naming the reason.
- [x] **One-line reports:** `report` gives the expected line for a paid approval, a decline, a referral, an approval waiting for sign-off, and a payment failure with the decision kept. A failed payment doesn't release the claim.
- [x] **Model settings:** the tests confirm the default model, low reasoning effort, `timeout` 90, `max_retries` 2, no `ModelRetryMiddleware`, and `MODEL_NAME=openrouter/free` as an override. No test calls a model.

## Phase 4 — The queue agent and the CLI

### Goal

One run works the whole queue, or a capped part of it, on its own. It keeps its to-do list true, puts failures right and finishes only when nothing is missed. It stops cleanly when interrupted.

### Architecture

- `agent/queue.py` has `run_queue(max_claims, run_id, llm=None, claim_llm=None, clock=monotonic) -> str`. It uses the `queue` instructions, `FinishCheck`, a model-call limit of `4 × max_claims + 10` and a matching `recursion_limit`.
- **Its tools**, all of them inside one `threading.Lock` for the run:
  - `list_waiting_claims`
  - `write_todos(todos)`: each item has `claim_id` (or null), `content` and `status`
  - `work_claim(claim_id)`: returns one line, as in "What `work_claim` reports"
  - `finish_run(summary)`: returns the backend's `409` reason as a tool error
- **Checks on `write_todos` in the backend:**
  - an item may be `completed` only if its claim has a decision
  - `left_for_handler` only if its claim is `needs_handler`
  - `in_progress` only if its claim is **In progress** or **Waiting**
  - `pending` only if its claim is **Waiting**

  A rejected write leaves the stored list unchanged.
- **`FinishCheck`** reads `GET /api/runs/{run_id}`. If the model stops while the run is unfinished, the middleware adds a message listing `missed` and any unfinished to-do items, then jumps back to the model.
- **`agent/__main__.py`:**
  - `uv run -m agent` caps the run at the number of waiting claims.
  - `uv run -m agent --max N` caps it at N; N must be at least 1.
  - `uv run -m agent CLM-1001` opens a run scoped to that claim and tries it at most twice, through `run`.
  - Each command prints the result lines and the summary with its counts. It exits `1` if a claim failed or was left for a handler.
  - A `try/finally` calls `interrupt_run` on any exit that isn't a finish.

### Success criteria

Each criterion is a pytest on stub models, with a scripted queue model and a `claim_llm` factory:

- [x] **The to-do list is stored and kept true:**
  - The run's lists are stored and shown by `GET /api/runs/current` as they tick off.
  - Marking a waiting claim `completed`, or a decided claim `left_for_handler`, returns an error and leaves the stored list unchanged.
- [x] **The agent chooses the order:** a queue model that works CLM-1010 before CLM-1002 has them decided in that order.
- [x] **Cap:**
  - `--max 2` with 25 waiting claims decides 2 and leaves 23 **Waiting**. The third `work_claim` returns a refusal line, and the run's claims number 2.
  - A cap of 1 works one claim. A cap of 30 works all 25 and finishes.
- [x] **Refusals:** `work_claim` on a decided claim, one waiting for sign-off, one left for a handler and an unknown ID each returns a refusal line. None changes `failed_attempts` or the run's claims.
- [x] **A failed claim does not stop the run, and is retried:**
  - A claim whose model raises on its first attempt returns a failure line, and the next claim is still decided.
  - The failed claim is taken again in the same run without using a second slot, then decided and paid once.
- [x] **Two failures:** a claim that fails on both attempts ends `needs_handler`. Its item can be set to `left_for_handler`, and the run finishes with a count of 1 left for a handler.
- [x] **Finishing too early:**
  - `finish_run` called with claims missed is refused, with their IDs.
  - A model that stops without tools is sent back by `FinishCheck`.
  - In both cases the missed claim is then worked.
  - A model that keeps stopping ends at the call limit. The run ends `interrupted`, not `finished`. Its fallback summary names the reason and the missed claims, its counts match the backend, and no claim is **In progress**.
- [x] **Concurrent tool calls**, each a single model message with several calls:
  - Two `work_claim` calls with a cap of 1 work exactly one claim.
  - `work_claim` and `finish_run` together with a cap of 2 never finish with a claim missed or **In progress**.
  - `write_todos`, marking a claim `completed`, sent together with `work_claim` on that claim never stores `completed` for a claim without a decision.
  - Two `write_todos` calls leave exactly one of the two lists stored.
- [x] **Run budget:**
  - With the clock past the deadline, `work_claim` refuses new claims and retries, and the run never goes past its model-call limit.
  - If claims are still missed, `finish_run` is never bypassed. The run ends `interrupted`, with a fallback summary naming "run budget spent" and the claims not reached, and its counts match the backend.
  - If nothing is missed, the run finishes normally.
- [x] **An interrupted run can't resume:**
  - A `KeyboardInterrupt` raised during a claim leaves the run `interrupted` and the claim **Waiting** with `failed_attempts` unchanged.
  - A run recovered as stale whose process keeps going gets `409` on its next `start_claim`, `write_todos` and `finish_run`. Its claim agent's next read and decision also get `409`. `run_queue` stops and changes no claim.
- [x] **No double decision or payment:** across all these tests, every claim has at most one row in `decisions` and one in `payments`.
- [x] **CLI:**
  - `--max 0` gives an argparse error.
  - `uv run -m agent CLM-1001` works only that claim, retrying once after a first failure.
  - **One claim, refused:** `uv run -m agent CLM-9999` prints `not found` and exits `1`, with no run created. `uv run -m agent CLM-1001`, once that claim is decided, prints a refusal and exits `1`. In both cases, and when the named claim fails twice, every other claim's status, `run_id` and activity are unchanged.
  - An empty queue prints `No waiting claims.` and exits `0`.
  - Starting a second CLI run while one is running prints the `409` and exits `1`.

## Phase 5 — The dashboard

### Goal

Let the team watch the run's to-do list fill in and tick off, see its counts and summary, see which sections the agent read on each claim, and read both sets of instructions.

### Architecture

- **`api.ts`** adds:
  - the `needs_handler` status
  - `failed_attempts`
  - the activity `detail`
  - the new event types
  - the `Run` and `Todo` types
  - `loadCurrentRun`
  - the instructions shape `{queue, claim}`
- **The queue page** gets a "Current run" panel, polled each second. It shows:
  - the run's status
  - the cap and the claims taken
  - the to-do list, with a badge for each item
  - the counts and summary, once the run has finished

  It shows "No runs yet" when the backend returns `404`. "Left for a handler" joins the status labels and counts, in the brand's alert color.
- **The claim page** shows each activity event with its detail, such as "Read Claims manual 9. Repeat claims" or "Run failed (timeout) and returned to the queue".
- **The instructions page** shows two read-only sections: "Running the queue" and "Working a claim".

### Success criteria

- [x] `npm run check:ts` passes. Vitest covers:
  - the run panel with no run
  - a running run with each to-do status
  - a finished run with its counts and summary
  - an interrupted run
  - a load error
  - the new status label
  - activity details
  - both instructions sections
- [x] **In the browser**, with the Playwright MCP server and a scripted run, the to-do items move from pending to in progress to completed without a reload. The counts and summary appear when the run finishes.
- [x] **A claim left for a handler** shows "Left for a handler" in the queue and on its page, with both failed events and their reasons.
- [x] **Instructions and accessibility:** `#/instructions` shows both sections with no edit control. The pilot's keyboard, focus, narrow-width and light and dark checks still pass.

## Phase 6 — End to end, the live run and the docs

### Goal

Prove that the harness works in the browser and on the real default model, say plainly what that does and doesn't prove, and leave the docs describing the product as it now is.

### Architecture

- **Browser fixture:** `agent/tests/browser_agent.py` gains a `--queue --max N` mode, which scripts both agents with reads and uses the pilot's gate to pause. Its one-claim mode opens a run scoped to its claim and reads the claim and the cited section before deciding. `e2e/harness.spec.ts` uses the isolated database fixture.
- **Live run:** reseed, leave `MODEL_NAME` unset, then run `uv run -m agent --max 5` against `npm run dev`. `data/evals/` stays closed.

### Success criteria

- [x] `npm run e2e` passes the pilot's five tests, with only label changes, and the new harness test. That test does the following:
  - A run capped at 2 pauses with its to-do list visible, then ticks off both claims.
  - One claim page shows a manual section read.
  - The finished panel shows the counts, and the other 23 claims stay **Waiting**.
- [x] **Live:** `uv run -m backend.reseed`, then `uv run -m agent --max 5` on `deepseek/deepseek-v4.1-flash`, works five claims with no help and prints five result lines and a summary. Afterwards:
  - `GET /api/claims` shows 5 claims out of **Waiting**, 20 still **Waiting** and none **In progress**.
  - The run is `finished`, and its counts match those five claims.
- [x] **Live, in the browser** (Playwright MCP): the to-do list fills in and is ticked off during the run. Each of the five claim pages shows its steps, including the read of the wording section it cites.
- [x] **Regression review:** a review of `git diff` against `chana_Blinder/day_3` on every test file in the regression table confirms that no assertion was removed or loosened beyond the changes that table allows.
- [x] **Docs:**
  - `docs/TECH_STACK.md` names the new default model, the two agents, the `run_id` on the entry point, and the timeouts and limits.
  - `docs/STATUS.md` covers the reseed and when it is refused, the three agent commands, Ctrl-C, and the run on the dashboard.
  - `docs/SPEC.md` matches the product.
- [x] `npm run check` passes ruff, pyright, pytest, ESLint, Prettier, tsc, vitest and Playwright, with both coverage thresholds at 80% or above.
- [x] The final report covers the results and any unchecked criterion. It also states what is still unproven:
  - whether the decisions are accurate
  - whether the real model chooses the right sections
  - recovery from real provider failures, which only the stubs test
  - the cost
  - a run on all 25 claims
  - running on Windows, beyond the scripts being written to work there

## Changes after approval (approved by the student on 2026-12-07)

The code-quality remediation of 2026-12-07 changed these approved points. The text above is left as approved.

| Approved | Changed to | Why |
|---|---|---|
| Queue-agent limit of `4 × max_claims + 10` model calls (Phase 4) | `6 × max_claims + 10` | The approved retry rule ("a failed claim is tried again", until it fails twice) and the queue instructions need three queue calls per attempt: mark the item in progress, `work_claim`, update the item. Two attempts per claim make six. With four, a run where every claim failed once hit the limit before the last retry; the regression test `test_every_claim_can_fail_once_and_be_retried_within_the_call_limit` shows it. The run budget and the claim limits are unchanged. |
| `finish_run` refuses while claims are missed, a claim is in progress or an item is unfinished | Also refuses a queue run while one of its claims has no `completed` or `left_for_handler` item; a run scoped to one claim has no list and is unaffected | The brief asks for a to-do list kept up to date with each item done or left for a handler. An empty or erased list let a run finish with nothing to watch. |
| The queue agent stops when the run budget is spent | It stops when the budget is spent while claims are still missed; with nothing missed it may tick off its list and finish | Matches the plan's criterion that a spent budget interrupts only while claims are missed, now that finishing needs the list ticked off. |
| The fallback summary names the missed claims (Phase 4 criteria) | It names the claims not reached and the unused slots | `missed` lists every waiting claim while the run is under its cap, so the old summary overstated what the run left undone. |
