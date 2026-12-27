# Plan: the agent's harness

This plan builds the brief in `docs/HARNESS.md`. The UnderCover Agent becomes two agents. A queue agent runs the whole queue: it plans a to-do list the dashboard shows, and it hands each claim to a fresh claim agent. The claim agent looks up the sections of the policy wording and the claims manual it needs, decides the claim and reports back in a line. Around both of them, the harness deals with failures, so one bad claim never stops a run or stays stuck in progress.

The work comes in five phases. Each phase is built with its tests, checked against its criteria, ticked off here and committed before the next one starts. `docs/PLAN.md` is the pilot's finished plan and stays as it is.

## How it fits together

```
uv run -m agent --max 5
  └── queue agent (create_agent)        tools: list_waiting_claims, write_todos, work_claim
        middleware: model retry, the check for missed claims
        │
        ├── write_todos ─────────► PUT /api/runs/{id}/todos ─────► the queue page shows the list
        │
        ├── work_claim("CLM-1020")      one claim at a time, within the run's cap
        │     start ─► claim agent (create_agent, a clean start for each claim)
        │                tools: get_claim, get_policy, get_claim_history,
        │                       get_contents, read_section, decide_claim, pay_claim
        │                middleware: model retry, tool retry
        │                each step ─► POST /api/claims/{id}/steps
        │     failed before a decision? ─► POST /api/claims/{id}/release
        │     ◄── one line: "CLM-1020  approve  $240.00  decided"
        │
        └── the summary ─────────► POST /api/runs/{id}/finish ────► the queue page shows it
```

## Key decisions

1. **Our own agents, no new framework.** Both agents are LangChain's `create_agent`, as in the pilot. The subagent is a plain tool, `work_claim`, that runs the claim agent with a fresh conversation. This is the same idea as the `task` tool in Deep Agents (Lab 2), built into our code as the brief asks.
2. **The to-do list is our own tool, kept in the backend.** LangChain's `TodoListMiddleware` keeps its list in the agent's memory and has three statuses. We need four (to do, in progress, done, left for a handler), and the dashboard has to see the list. So `write_todos` replaces the whole list each time, as that middleware does, but it writes the list to the run's record in the backend.
3. **The code enforces the rules, and the instructions explain them.** The model is told the cap, but `work_claim` enforces it. A retried claim counts once against the cap. `work_claim` also works one claim at a time behind a lock, because LangGraph runs parallel tool calls on separate threads (I checked), and two claims at once could go over the cap.
4. **"Left for a handler" means the agent could not decide the claim.** A claim that fails twice gets a new fifth status, `left_for_handler`, shown in Rust Crimson, the brand's fifth color. A referral is still a decision, and so is an approval waiting for sign-off, so on the to-do list both are done. If you read "left for a handler" as including referrals, say so and I'll change it.
5. **Failures are counted on the claim, in the backend.** A new operation, `release_claim`, puts a claim that is in progress back to `waiting`, or to `left_for_handler` at its second failure, and records the reason as a step. It refuses a claim that is not in progress. Deciding already moves a claim out of in progress, so a decided claim can never be released and decided again, and the payment rules from the pilot still pay a claim only once. The count lives on the claim, so a claim that failed in one run and fails again in the next is left for a handler.
6. **Problems are put right in layers, each at the lowest level that can fix it.**
   - A model request times out after 120 seconds, and the client still retries rate limits up to 10 times, as in the pilot.
   - `ModelRetryMiddleware` retries a failed model call 3 times with backoff. This catches provider errors that get past the client, such as an error returned in place of a reply.
   - `ToolRetryMiddleware` retries a claim tool whose call to the backend fails to connect, for example while `npm run dev` reloads the backend.
   - A limit of 50 steps stops a claim agent that goes round in circles.
   - Whatever still fails, `work_claim` catches it, releases the claim and reports the failure in its one line. The run goes on.
7. **The check for missed claims is middleware.** When the queue agent tries to finish, an `after_model` hook looks for waiting claims the run should still work: claims it tried that went back in the queue, and claims it hasn't tried while it is under its cap. If it finds any, it names them and sends the agent back to work. It does this at most twice, so a run always ends. The instructions also tell the agent to check for itself before it writes the summary.
8. **The documents are read section by section, and the backend records each read.** `get_contents` lists a document's sections and the topics in each. For example, section 7 of the manual lists "Wild animals" and "Vehicles", so the agent can find a rule without reading everything. `read_section` returns one section and records the read on the claim, so the claim page lists what the agent read without picking it out of the steps. The whole-document `GET /api/policy-wording` and its tool go, because nothing needs them any more.
9. **Instructions in two files.** `backend/instructions/queue.md` covers running the queue and `backend/instructions/claim.md` covers working a claim. `GET /api/instructions` returns both, and the instructions page shows both. I write them from the policy wording, the claims manual and this brief. I never open `data/evals/`.
10. **One named claim skips the queue agent.** `uv run -m agent CLM-1001` sends the claim through the same `work` function that `work_claim` uses, so the same failure rules apply. It has no run and no to-do list.
11. **Every run has a cap.** A run with no `--max` is capped at the number of waiting claims when it starts. That keeps the cap a required input, because the API has no optional inputs.
12. **The one-line report comes from the backend's record of the claim, not from the model's reply**, so it can't be wrong about the decision, the payout or the status.
13. **The default model is `deepseek/deepseek-v4.1-flash` at low reasoning effort.** `MODEL_NAME` still overrides it, as before.
14. **No new dependencies.** The middleware is part of `langchain`, which is already installed.

## The API: what changes

| Method | Path                               | `operation_id`    | What it does                                                                                    |
| ------ | ---------------------------------- | ----------------- | ----------------------------------------------------------------------------------------------- |
| GET    | `/api/documents/{document}`        | `get_contents`    | The sections of `policy_wording` or `claims_manual`, with the topics in each and the version    |
| POST   | `/api/claims/{claim_id}/reads`     | `read_section`    | One section of a document, given the document and the section number; the read is recorded on the claim |
| POST   | `/api/claims/{claim_id}/release`   | `release_claim`   | Put a claim in progress back in the queue with the reason it failed, or leave it for a handler at its second failure |
| POST   | `/api/runs`                        | `start_run`       | Start a run with its cap                                                                        |
| GET    | `/api/runs/current`                | `get_current_run` | The latest run with its to-do list and summary, or null if there is none                       |
| PUT    | `/api/runs/{run_id}/todos`         | `update_todos`    | Replace the run's to-do list                                                                    |
| POST   | `/api/runs/{run_id}/finish`        | `finish_run`      | Finish the run with its summary for the handlers                                                |
| GET    | `/api/instructions`                | `get_instructions`| Now returns `queue` and `claim`, the two sets of instructions                                   |
| GET    | `/api/policy-wording`              | removed           | Replaced by `get_contents` and `read_section`                                                   |

A claim gains `failures` and `reads`, the sections read with their titles and times. The queue's summary rows gain `submitted_on` and `failures`, so the queue agent can plan without opening each claim. A to-do item has a `content` and a `status`: `to_do`, `in_progress`, `done` or `left_for_handler`. A step can now also be of the kind `error`.

## A claim's life, now

```
waiting ──start──► in_progress ──decide──► decided, or waiting_for_sign_off  (as in the pilot)
   ▲                    │
   └──release, first failure
                        └──release, second failure──► left_for_handler
```

## The two agents

**The claim agent** has seven tools. `get_claim`, `get_policy`, `get_claim_history`, `decide_claim` and `pay_claim` stay from the pilot. `get_contents(document)` and `read_section(claim_id, document, section)` replace `get_policy_wording`. It still has no tool to start a claim, record steps, sign off or list the queue. Its instructions follow section 4 of the manual, "Working a claim". It finds the benefit in the wording's contents and reads that section and the plan table in section 1. It checks the manual's contents for documents (section 5), the payout (section 6), interpretation notes (section 7), conflicts (section 8), repeat claims (section 9) and meals without receipts (section 10), and reads what applies. Then it records the decision and pays, as in the pilot, and finishes with one plain line.

**The queue agent** has three tools:

- `list_waiting_claims()`: each waiting claim's id, type, summary, amount claimed, date submitted and number of failures. It shows no customer names, because the queue agent doesn't need them.
- `write_todos(todos)`: replaces the run's to-do list.
- `work_claim(claim_id)`: hands the claim to a fresh claim agent and returns its one line, which gives the decision and payout or the failure.

Its instructions tell it to list the waiting claims, plan one to-do item per claim it will work within the cap, and choose the order itself. It keeps each item's status up to date as it goes: a claim that comes back to the queue goes back to "to do" and is tried again, and a claim left for a handler is marked so. It works one claim at a time. Before it finishes, it lists the waiting claims again. It ends with a short summary for the handlers: the claims worked, what was approved, declined and referred, the total paid, the payouts waiting for sign-off, any claims left for a handler and why, and how many claims the cap left waiting.

## The command line

- `uv run -m agent`: one run over every waiting claim, with the order chosen by the agent
- `uv run -m agent --max 5`: a run capped at five claims, with the rest left waiting
- `uv run -m agent CLM-1001`: one named claim

Each claim prints its line as it finishes, and a run prints its summary at the end. If no claims are waiting, it says so and starts no run.

---

## Phase 1: The manual and the wording, section by section

**Builds**

- `backend/documents.py`: reads `data/policy_wording.md` and `data/claims_manual.md` and splits each at its `## N. Title` headings. It lists a section's topics from the bold labels that start its paragraphs, such as `**Wild animals.**`. The versions come from `data/company.json`. It is a router with `get_contents`.
- `read_section` and a `reads` table (claim, document, section, title, time). `Claim.reads` lists the sections in the order they were read. An unknown claim or section returns 404, and an unknown document returns 422.
- `GET /api/policy-wording` is removed.
- The claim agent's tools: `get_contents` and `read_section` replace `get_policy_wording`.
- `backend/instructions.md` is rewritten for working one claim from the wording and the manual, as described under "The two agents". It moves to `backend/instructions/claim.md` in Phase 4.
- The model: `deepseek/deepseek-v4.1-flash` at low effort by default, `MODEL_NAME` when set, and a 120-second timeout.
- The dashboard: a "What the agent read" panel on the claim page, showing each document, section number and title in the order they were read. It refreshes while the claim is in progress.
- `docs/SPEC.md`: the manual leaves "Not for now", and decisions follow the wording and the manual.

**Why first:** it changes what a claim agent does, and nothing else depends on it. Switching the model now means every live check from here on runs on the new default.

**Success criteria**

- [x] `curl -s localhost:8000/api/documents/claims_manual | jq '.version, (.sections | length), (.sections[] | select(.section == 7) | .topics | index("Wild animals") != null)'` prints `"2026.2"`, `14` and `true`.
- [x] `curl -s localhost:8000/api/documents/policy_wording | jq '.version, (.sections | length), .sections[0].title'` prints `"2026.1"`, `12` and `"Your plan"`.
- [x] Posting `{"document": "claims_manual", "section": 10}` to `/api/claims/CLM-1022/reads` returns the title `"Meals without receipts"` and text that contains `$35 per traveler`. Afterwards `curl -s localhost:8000/api/claims/CLM-1022 | jq '.reads[0] | .document, .section, .title'` prints `"claims_manual"`, `10` and `"Meals without receipts"`.
- [x] Section 99 returns 404, the document `faq` returns 422, CLM-9999 returns 404 and `/api/policy-wording` returns 404.
- [x] Tests pass: splitting both documents, the topics of manual sections 2 and 7, reads recorded in order on the right claim, and the contract test for every new operation.
- [x] Agent tests pass on a stub model:
  - [x] A scripted run that calls `get_contents` and reads wording section 3 and manual section 10 has both reads on the claim, and both calls and results in its steps.
  - [x] The claim agent's tools are exactly `get_claim`, `get_policy`, `get_claim_history`, `get_contents`, `read_section`, `decide_claim` and `pay_claim`.
  - [x] `model()` uses `deepseek/deepseek-v4.1-flash` at low effort with a 120-second timeout by default, and `MODEL_NAME` when set.
- [x] `grep -rn "evals" backend agent` prints nothing.
- [x] Vitest: the "What the agent read" panel lists the reads, and shows "Nothing read yet." when there are none. End to end: reads posted through the API appear on the claim page without a reload.
- [x] Live, on a freshly seeded backend: `uv run -m agent CLM-1020` (a monkey takes the bag) prints one line. CLM-1020's `reads` include sections of both the wording and the manual, and I report whether the agent found the wild animals note in manual section 7. If the agent misses what the manual says, I fix the instructions from the manual, never from the answer key.
- [x] In the browser with the Playwright MCP server: the new panel looks right in light and dark mode, and the console shows no errors.
- [x] `npm run check` passes.

## Phase 2: Failures put right

**Builds**

- The backend: a `failures` count on each claim, the status `left_for_handler` and the step kind `error`. `release_claim` takes a reason. It refuses a claim that is not in progress with 409. Otherwise it adds one to `failures` and moves the claim back to `waiting`, or to `left_for_handler` at the second failure, and records an error step such as `Attempt 1 failed: APITimeoutError: Request timed out. Back in the queue.` The limit of two failures is one constant in the backend.
- The queue's summary rows gain `submitted_on` and `failures`.
- `agent/main.py`: `work(claim_id)` starts the claim and runs the claim agent. If the run raises, or ends without a decision, `work` releases the claim. Then it returns the claim's line from the backend's record. `run()` no longer starts the claim, because `work` does. The claim agent gets `ModelRetryMiddleware`, `ToolRetryMiddleware` for connection errors to the backend, and the 50-step limit.
- The command line uses `work` for one claim and, for now, for each waiting claim in turn. Phase 4 replaces that loop.
- The dashboard: "Left for a handler" in the queue's counts and rows, error steps shown as alerts in the timeline, and a decision panel that says the agent could not decide the claim and it is left for a handler.

**Why now:** `work` is the core of the subagent. Making it safe before anything runs many claims means Phase 4 only has to organize the work.

**Success criteria**

- [x] Backend tests pass: a release moves the claim back to `waiting` with `failures` 1 and an error step; a second release leaves it for a handler; a waiting, decided or sign-off claim can't be released (409); an unknown claim returns 404; a claim left for a handler can't be started.
- [x] Agent tests pass on stub models:
  - [x] A model that raises puts the claim back in the queue, records the error step and returns `CLM-1003  failed: ...  waiting`.
  - [x] Failing a second time leaves it for a handler.
  - [x] A model that stops without deciding counts as a failure.
  - [x] A model that raises once and then answers ends with the claim decided, because the retry rides it out. The retry's wait is set to zero in tests.
  - [x] A tool whose backend call fails to connect once is retried and the claim is decided.
  - [x] A model that never stops calling tools is stopped at the step limit and the claim is released.
  - [x] A run that fails after recording its decision keeps the decision and is not released.
- [x] A walkthrough with curl: start CLM-1003 and release it, and `jq '.status, .failures'` prints `"waiting"` and `1`. Start and release it again, and it prints `"left_for_handler"` and `2`. Its steps show both errors. Releasing a decided claim returns 409. `uv run -m backend.seed` resets it.
- [x] A live check that costs nothing: `MODEL_NAME=no-such/model uv run -m agent CLM-1001` prints a `failed` line ending `waiting`, with no traceback. Running it again prints one ending `left_for_handler`.
- [x] Vitest and end-to-end: a claim released twice through the API shows "Left for a handler" in the queue and on its page, with both errors in its steps, without a reload.
- [x] In the browser with the Playwright MCP server: the new chip and the error steps look right in light and dark mode.
- [x] `npm run check` passes.

## Phase 3: The run and its to-do list

**Builds**

- `backend/runs.py`, a router: a `runs` table with the cap, the to-do list as JSON, the summary, and the start and finish times. It has `start_run`, `get_current_run`, `update_todos` and `finish_run`. A cap below 1 returns 422, an unknown status on a to-do item returns 422, changing or finishing a finished run returns 409, and an unknown run returns 404.
- The dashboard: a panel at the top of the queue page for the current run. It shows when the run started and its cap, progress such as "3 of 5 done", and the to-do list, with each item's status as a chip: To do in Sand Tan, In progress in Steel Navy, Done in Pine Green and Left for a handler in Rust Crimson. Once the run is finished it shows the summary. Before any run, it says "The agent has not run yet."

**Why now:** as in the pilot, the records and their rules come first and are tested through the API, before an agent writes to them.

**Success criteria**

- [x] Backend tests pass for each operation and each rule above, and for `get_current_run` returning the latest run, or null before the first.
- [x] A walkthrough with curl: `POST /api/runs` with `{"max_claims": 5}` returns a run with no to-do items. A `PUT` of two items comes back from `/api/runs/current`. Finishing with a summary sets `finished_at`. A second finish returns 409.
- [x] Vitest: the panel renders the to-do items with their status labels, the progress count, the summary once finished and the empty state, and it updates on its interval.
- [x] End to end: a run started through the API appears on the queue page. Its to-do items move from To do to In progress to Done without a reload, and the summary appears when it finishes.
- [x] In the browser with the Playwright MCP server: the panel looks right in light and dark mode, and the console shows no errors.
- [x] `npm run check` passes.

## Phase 4: The queue agent and a fresh subagent for each claim

**Builds**

- `backend/instructions/queue.md` and `backend/instructions/claim.md`. `GET /api/instructions` returns `{queue, claim}`. The instructions page shows both, under "Running the queue" and "Working a claim", read only.
- `agent/queue.py`:
  - `run_queue(max_claims)` starts a run and builds the queue agent with its three tools. It streams the agent, then finishes the run with the agent's final message as the summary, and returns the summary.
  - `work_claim` holds the lock, checks the cap, calls `work`, then prints the claim's line and returns it.
  - The check for missed claims, as an `after_model` hook.
  - `ModelRetryMiddleware`, and a step limit of 500 for the run.
- `agent/__main__.py`: `--max N`, the claim id, or neither, as under "The command line". A claim id and `--max` can't be used together.

**Why now:** every piece the queue agent organizes is in place: safe claim work, the run's record and the dashboard to show it. This phase is about organizing the work, so it is tested with a stub queue model and a stand-in for the claim agent.

**Success criteria**

- [x] Agent tests pass on a stub queue model, with a stand-in claim agent that decides through the API or raises:
  - [x] **The to-do list is stored:** the list from `write_todos` comes back from `/api/runs/current`, and the summary is stored when the run finishes.
  - [x] **The cap:** with a cap of 2, a third `work_claim` is refused with a message about the cap, and that claim stays waiting. A retried claim doesn't count twice.
  - [x] **A failed claim does not stop the run:** CLM-1003 raises, and the run goes on to decide CLM-1004.
  - [x] **A failed claim goes back in the queue and is tried again:** CLM-1003 fails, then is decided on a second `work_claim`. Its `failures` is 1, and its steps hold both attempts and the error between them.
  - [x] **A claim that fails twice is left for a handler**, and `work_claim` on it again is refused without starting it.
  - [x] **The check for missed claims:** a stub that tries to finish after one claim of a cap of two is sent back with a message naming the waiting claims, works the second, then finishes. A stub that keeps trying to finish is let go after two reminders.
  - [x] Two `work_claim` calls in one turn are worked one after the other, and the cap still holds.
  - [x] `work_claim` on a decided claim is refused and records nothing on it.
  - [x] The queue agent's tools are exactly `list_waiting_claims`, `write_todos` and `work_claim`. `list_waiting_claims` shows only waiting claims, with no customer names. Each agent's system prompt is its instructions from the API.
  - [x] The command line: `--max 2` starts a run capped at 2, no argument caps at the number of waiting claims, a claim id works that claim alone with no run, and with nothing waiting it says so and starts no run.
- [x] Vitest and end to end: the instructions page shows both sets of instructions, with nothing to edit.
- [x] A short live run on a freshly seeded backend: `uv run -m agent --max 2` prints two claim lines and a summary. `/api/runs/current` shows both items done and the summary. 23 claims are still waiting and none are in progress.
- [x] `npm run check` passes.

## Phase 5: Five claims on the real model, and the docs

**Builds**

- No new features. The capped run on the default model, the fixes it turns up in the instructions or the code, and the docs.
- `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is: the two agents, the run and its to-do list, the new status, the documents by section, the model and every command.

**Why last:** the earlier phases prove the wiring and the rules with stubs. This one shows the head of claims operations what "done" looks like in the brief.

**Success criteria**

- [x] After `uv run -m backend.seed`, with `npm run dev` running, `uv run -m agent --max 5` works five claims on its own on `deepseek/deepseek-v4.1-flash`, printing a line for each and a summary, for a few cents.
- [x] Afterwards `curl -s localhost:8000/api/claims | jq '[.[].status] | group_by(.) | map({(.[0]): length}) | add'` shows 20 `waiting`, none `in_progress`, and 5 decided, waiting for sign-off or left for a handler.
- [x] `curl -s localhost:8000/api/runs/current | jq '.finished_at != null, [.todos[].status], .summary'` shows the run finished, every claim's to-do item done or left for a handler, and the summary.
- [x] In the browser with the Playwright MCP server, on the queue page during the run: the to-do list appears, items move to In progress and then Done without a reload, and the summary appears at the end. I take screenshots along the way.
- [x] Each of the five claim pages shows the agent's steps and a "What the agent read" list, and at least one cites a section of the manual.
- [x] No payout over $1,000 has a payment without a sign-off, and every decided claim has a decision, a reason and a policy section, checked with curl and jq.
- [x] I read each of the five decisions against the wording and the manual, and report anything that looks wrong, along with the order the agent chose. This is a spot check, not a score, and `data/evals/` stays closed.
- [x] `uv run -m backend.seed` resets the queue to 25 waiting claims.
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` are up to date.
- [x] `npm run check` passes, and I report its results.

---

## Not in this plan

- Working claims in parallel. A run works one claim at a time.
- What a handler does with a claim left for a handler. The dashboard shows the claim and why it failed, but the spec doesn't ask for a handler to decide it or put it back.
- Stopping a run by hand. Pressing Ctrl-C in the middle of a claim leaves it in progress. `curl -X POST localhost:8000/api/claims/<id>/release -H 'Content-Type: application/json' -d '{"reason": "Stopped by hand"}'` puts it back.
- Earlier runs. The queue page shows the current run only.
- The manual's rules on records and letters (sections 12 to 14): the manual's version and the calculation on each decision record, and writing to customers. The spec still rules out messages to customers.
- Scoring the agent against `data/evals/`. Nothing opens that folder until you ask.

## Notes from the build

- **Phase 1, the live run on CLM-1020:** on `deepseek/deepseek-v4.1-flash` the agent found the wild animals note in manual section 7, approved $240.00 (First plan, $500 per-item limit, no deductible, the guide's letter accepted as evidence) and paid it, in about 16 seconds. It read 13 sections, more than it needed; the instructions get tightened on the Phase 5 run.
- **The decision panel's "Policy wording" label is now "Rests on"**, because a decision can rest on sections of the manual as well as the wording.
- **A flaky test from Phase 1, fixed in Phase 2.** The scripted run reads two sections in parallel, so the reads are recorded in the order they finish. The test now compares them as a set.
- **Phase 2, the live check on an unknown model:** both runs printed a `failed` line with no traceback, first ending `waiting` and then `left_for_handler`. OpenRouter's error text includes the account's user id, so it appears in the error step on the claim. A reseed clears it.
- **Phase 3, the to-do list wraps into columns** on a wide screen, so a run of 25 claims doesn't push the queue far down the page.
- **Phase 4, a paid claim's line ends with `paid`**, such as `CLM-1001  approve  $420.00  decided  paid`, so the queue agent can total what was paid in its summary.
- **Phase 4, stub replies must be fresh messages.** LangGraph gives a message an id when it's added, so a test that reused one reply object replaced the earlier message instead of adding a new one, and the agent looped. Each scripted reply is now a new message, as a model's are.
- **Phase 4, the live run capped at two:** the agent planned three items, worked CLM-1001 ($420.00) and CLM-1002 ($580.00, after the carrier's $400 and the $50 deductible, with the suit counted as one set), ticked all three off and wrote a correct summary, in 48 seconds. 23 claims stayed waiting. It worked them in queue order and read up to 16 sections a claim, which Phase 5 tightens.
- **Phase 5, the claim instructions were tightened before the live run.** In Phases 1 and 4 the claim agent read 13 to 16 sections a claim, most of them just in case. `backend/instructions/claim.md` now names the sections almost every claim needs (wording 1, the benefit and 9; manual 5 and 6) and says when to read each of the others, and it summarizes manual sections 2 and 4 so the agent needn't read them. In the run it read 6 to 9 sections a claim, and every decision still cited the sections it rested on.
- **Phase 5, the live run capped at five** took about 80 seconds, and the day's whole OpenRouter spend, the two-claim run in Phase 4 included, was $0.057. The agent chose the five claims submitted earliest, oldest first: CLM-1001, CLM-1008, CLM-1011, CLM-1018, CLM-1010. Nothing failed, so the check for missed claims had nothing to name.
- **Phase 5, the spot check against the wording and the manual** found nothing wrong:
  - CLM-1001, trip delay: approved, $420.00, paid. Delayed about 19 hours on the way home, past the 6-hour wait on Premium, with the hotel under the $350 a night cap and no deductible.
  - CLM-1008, trip cancellation: approved, $2,240.00, waiting for sign-off. A tornado made the home uninhabitable (wording section 2, reason 3). $2,440 prepaid, less the $200 airline credit, under the $2,800 trip cost, with no deductible.
  - CLM-1011, lost bag: approved, $1,150.00, waiting for sign-off. Pairs and sets applied: the suit and the camera with its lens count as one item each, capped at $300, and the four shirts count separately, for $1,550. Then the carrier's $350 and the $50 deductible come off.
  - CLM-1018, bag snatched: referred with a document request for proof of value for the $420 jacket, bought for cash with no receipt (manual section 5). A snatch is never unattended, and the police report was made within the hour.
  - CLM-1010, dental treatment: declined under the general exclusion for losses while impaired by alcohol (wording section 9), which the clinical notes support.

## After the build

A code review after Phase 5 found the agent's code badly organized: backend URLs written out in three modules, two ways to call the backend, the queue agent reaching into the claim agent's module for the model and the retries, its tools built as closures, and both sets of instructions written as step-by-step scripts. The notes above describe the code as it was built. `docs/STATUS.md` describes it as it is now:

- The agent is four modules: `api.py`, `harness.py`, `tools.py` with `context_schema` and `ToolRuntime`, and `claims.py`.
- The backend has a router for each part of its API.
- The instructions give a goal and rules.

`docs/CODE_STANDARDS.md` and `docs/PROCESS.md` gained the rules and the review step that would have caught it.

After the restructure, a live run capped at five claims, on a reseeded database, worked CLM-1001 to CLM-1005 in about 80 seconds. All five were approved: CLM-1001 for $420.00, CLM-1002 for $580.00, CLM-1004 for $186.00 and CLM-1005 for $243.00 (a passport eaten by a giraffe, under the manual's note on wild animals) were paid, and CLM-1003 for $3,750.00 (a fractured wrist, $3,800 less the $50 deductible) waits for sign-off. A spot check against the wording and the manual found all five right. Without the script, the claim agent read 8 to 15 sections a claim, about 12 on average, against 6 to 9 with it.
