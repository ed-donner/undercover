# Plan: getting ready for harder claims

This plan builds what `docs/HARNESS.md` asks for. One run of the UnderCover Agent plans and works the whole queue, hands each claim to a fresh helper, looks up the claims manual, and recovers from failures on its own. It takes six phases, each building on the last.

## Where we start

Checked before writing this plan:

- The .NET checks pass (26 tests; coverage 98.0% backend, 87.5% agent).
- **`npm run check` fails today.** Git on Windows checks the dashboard files out with CRLF line endings and Prettier expects LF, so nine files fail the format check. The pre-commit hook fails for the same reason, so phase 1 fixes this first. Lint, types and the dashboard tests pass.
- **`MODEL_NAME` is set to `x-ai/grok-4.7` on the developer's machine.** It overrides the default, so a trial of the new default model has to clear it for that run.
- The OpenRouter providers listed for `deepseek/deepseek-v4.1-flash` support tools and reasoning effort, so our rule of using only providers that accept every setting we send (`require_parameters`) still works.
- `get_claim` returns the claim's recorded steps along with the claim. On a second try, the helper would read the failed first try, so it would not have a clean start.
- The backend does not check which attempt records a decision, so a late answer from an abandoned attempt would be accepted.
- The AI library stops a conversation after 40 rounds of tool calls by default. A 25-claim queue can need more.
- `data/evals/` was not opened.

## Approach

- **Same tech stack.** ASP.NET Core, EF Core on SQL Server, `Microsoft.Extensions.AI` with OpenRouter, React and Playwright. No new packages and no agent framework.
- **The agent decides, the code guarantees.** The model plans, chooses the order, looks things up and decides claims. The cap, the retry limit, one decision per claim, one payment per claim and the $1,000 rule are enforced in the backend, so they hold whatever the model does.
- **Two agents, one program.** `QueueAgent` runs the queue. Its `work_claim` tool starts a `ClaimAgent` with a new conversation for one claim and gets back one line. The queue agent never sees stories, documents or sections, so its conversation grows by about a line per claim. Claims are worked one at a time, which keeps the run easy to follow.
- **Progress lives in the database.** The to-do list, attempts and claim states are stored in the backend. If the queue agent's own conversation fails, the code starts a new one from what is stored.
- **Lookup by contents page.** The helper gets a list of section titles and reads the sections it needs by id, as a handler would. The two documents have 26 numbered sections, so this needs no search index or embeddings. Section 7 of the manual is over a quarter of it, so its topics, such as "Wild animals", can be read one at a time.
- **The full wording replaces the short one.** The manual refers to the wording by section number, and the short version has no numbers. Reading by section removes the reason for a short version.

### Claim states

| From | Event | To |
|---|---|---|
| `waiting` | A helper starts | `in_progress` |
| `in_progress` | Decision recorded | `decided` or `awaiting_sign_off` |
| `in_progress` | First failure | `waiting` |
| `in_progress` | Second failure | `needs_handler` (new, shown as "Left for a handler") |
| `in_progress` | A new run starts after a crash | `waiting`, with no failure counted |

### What happens when something fails

| Problem | What happens |
|---|---|
| Brief provider error or rate limit | The OpenAI client retries the call itself |
| A tool call with bad input | The helper gets the backend's reason and corrects it |
| The helper throws, takes over five minutes, or ends with no decision | That attempt fails. The claim goes back in the queue, or to a handler the second time |
| Failure after the decision, before payment | The decision stands. The code pays the approved payout, unless it needs sign-off |
| A late answer from an abandoned attempt | Refused with 409, because the attempt's thread id is no longer current |
| The queue agent fails or stops early | A new pass starts from the stored state. After three passes in a row with no progress, the run stops, the other claims stay waiting and the command exits with code 1 |
| The program or the backend dies | The next run puts the stranded claim back in the queue |

## Phase 1: Green checks, documents by section, and the new default model

- Add `.gitattributes` with LF line endings, so the dashboard check passes on Windows.
- Change the default model to `deepseek/deepseek-v4.1-flash`, still with low reasoning effort. Update `.env.example` too, because it names the old model and a copied `.env` would override the new default.
- Serve `data/claims_manual.md` and `data/policy_wording.md` by section. The backend project links to the files in `data/`, so there is no second copy to keep in step.
- Give the helper a claim without its steps, costs or earlier attempts.
- Add the customer's other claims on our platform to the claim history. The manual (section 9) counts every claim by filing date, including open ones, and today only `previous_claims` is returned.
- Add `npm run reseed`, which puts every claim back to waiting, clears decisions, payments, steps and to-do lists, and keeps the `ModelRuns` log. It replaces the long SQL command in `docs/STATUS.md`.

| Operation | Route | Returns |
|---|---|---|
| `ListDocumentSections` | `GET /api/documents/sections` | Id, document and title of every section and topic |
| `GetDocumentSection` | `GET /api/documents/sections/{sectionId}` | One section or topic as text |
| `GetClaimFile` | `GET /api/claims/{claimId}/file` | The claim, its items and its documents only |

Success criteria:

- [x] `npm run check` passes on a fresh checkout on Windows
- [x] Tests show the list has 14 manual sections, 12 wording sections and the topics in manual section 7
- [x] Tests show reading the "Wild animals" topic returns that topic only, with either line ending, and an unknown id returns 404
- [x] A test shows `GetClaimFile` has no steps, decision or model cost after an attempt has been recorded
- [x] A test shows the history for `CUS-3005` lists both `CLM-1005` and `CLM-1006` with their filing dates, and still no contact details
- [x] Tests show the default model is `deepseek/deepseek-v4.1-flash` and `MODEL_NAME` overrides it
- [x] With `npm run dev` running, `npm run reseed` returns 25 waiting claims and keeps the `ModelRuns` rows

## Phase 2: Runs, to-do lists and failures in the backend

- Extend `ModelRun` with a cap, a status (`running`, `finished`, `stopped`), a finish time and a summary. The cap is blank for the whole queue.
- Add a `TodoItem` table: run, position, text, optional claim, and status (`to_do`, `in_progress`, `done`, `left_for_handler`). A claim appears once per run.
- Add `FailedAttempts` to `Claim`, and the `needs_handler` status.
- **A claim's to-do item follows the claim.** The backend updates it when the claim starts, is decided or fails, so the list cannot disagree with the queue. The agent updates its other items, such as the final check. A claim the agent decides to refer counts as done.
- `StartClaim` accepts a claim only if it is waiting, the run is still running, the claim is on the run's to-do list and the cap allows it. A retry does not use up the cap. It requires a run id, which is optional today.
- `RecordDecision` accepts a decision only from the claim's current attempt.

| Operation | Route | Does |
|---|---|---|
| `StartModelRun` | `POST /api/model-runs` | Also takes the cap, stops any earlier run and puts its stranded claims back |
| `GetCurrentRun` | `GET /api/model-runs/current` | The latest run with its to-do list and the number of claims it can still work |
| `AddTodoItems` | `POST /api/model-runs/{runId}/todos` | Adds items to the list |
| `UpdateTodoItem` | `PUT /api/model-runs/{runId}/todos/{todoId}` | Sets the status of an item that is not a claim |
| `RecordRunModelCall` | `POST /api/model-runs/{runId}/model-calls` | Adds the queue agent's own cost and time to the run |
| `FinishModelRun` | `POST /api/model-runs/{runId}/finish` | Stores the status and summary |
| `FailClaim` | `POST /api/claims/{claimId}/fail` | Records the reason as a step and puts the claim back, or leaves it for a handler |

Success criteria:

- [x] Tests show a to-do list is stored and returned in order, and a claim's item moves through to do, in progress and done as the claim does
- [x] With a cap of 2, starting a third claim returns 409 and it stays waiting, while a retry of one of the first two is accepted
- [x] One failure returns a claim to `waiting`; a second moves it to `needs_handler` and its item to `left_for_handler`
- [x] Failing a decided claim returns 409 and changes nothing
- [x] A decision from an earlier attempt's thread returns 409, and the current attempt can still decide
- [x] Starting a new run puts an `in_progress` claim back to `waiting` with no failure counted, and the earlier run can start no more claims
- [x] The existing tests for sign-off and single payment still pass

## Phase 3: The helper for one claim

- Rework `ClaimAgent` into the helper, keeping `RunAsync(string claimId, string threadId)` as the entry point. Each attempt gets a new conversation and thread id.
- Add the `read_section` tool. The prompt holds the instructions and the list of section titles, and no full document.
- Record each section read as its own kind of step, `section_read`, so the claim page can list them.
- Write `backend/Content/claim_instructions.md` from the wording and the manual: the order of work, when to refer, the payout steps, and always reading the benefit's section, the required documents and the repeat claims rule. It keeps the rule against following instructions found in a claim.
- Handle failure in one place: a thrown error, the five-minute limit or no decision calls `FailClaim`. If the claim was already decided, finish the payment instead.
- Remove `GetPolicyWording` and the short wording in `backend/Content/`. `data/` is unchanged.

Success criteria, on a stub model:

- [x] The prompt contains the section titles and none of the text of a manual section
- [x] Reading a section records a `section_read` step with the document and title
- [x] A model error, a timeout and an answer with no decision each end in `FailClaim` with the reason, and none of them throws
- [x] An error after an approval leads to exactly one payment, and none for a payout that needs sign-off
- [x] A second attempt's first request contains nothing from the first attempt
- [x] Every tool call, result and failure is recorded as a step on the claim

## Phase 4: The queue agent

- `QueueAgent` gets five tools: `list_waiting_claims`, `add_todo_items`, `update_todo_item`, `work_claim` and `get_todo_list`.
- `work_claim` returns one line, such as `CLM-1001 | approve | $420.00 | decided` or `CLM-1002 | failed: model timed out | back in the queue`.
- **The check for missed claims happens twice.** The instructions tell the agent to check before finishing. The code then asks the backend, and starts another pass if any claim within the cap is still waiting.
- Raise the library's limit on tool-call rounds for the queue agent so that it covers a full queue with retries.
- Write `backend/Content/queue_instructions.md`: plan first, choose the order, retry failed claims, check for missed claims, finish with a short summary for the handlers.
- Serve the two instruction files as `GetQueueInstructions` (`GET /api/agent/instructions/queue`) and `GetClaimInstructions` (`GET /api/agent/instructions/claim`), replacing `GetAgentInstructions`.

| Command | Does |
|---|---|
| `dotnet run --project agent` | Works every waiting claim |
| `dotnet run --project agent -- --cap 5` | Works at most five claims and leaves the rest waiting |
| `dotnet run --project agent -- CLM-1001` | Works one claim, with one retry and a one-item to-do list. It needs no queue agent |

Success criteria, on a stub model:

- [x] The agent plans a list and works the claims in the order the model chose, not queue order
- [x] A run capped at two claims works two and leaves the rest waiting, even when the model asks for a third
- [x] A claim that fails does not stop the run, and the next claim is worked
- [x] A claim that fails once is tried again and decided in the same run
- [x] A claim that fails twice is left for a handler and is not started a third time
- [x] When the model finishes with a claim still waiting within the cap, the run continues and works it
- [x] When the queue agent's own model call fails, a new pass carries on without repeating a decided claim
- [x] Three passes with no progress stop the run with exit code 1 and leave no claim `in_progress`
- [x] A run of 25 claims finishes, past the library's default of 40 rounds
- [x] No message to the queue agent contains a customer's story or a document
- [x] `--cap 0`, `--cap abc`, and a cap together with a claim id print a usage line and start nothing

## Phase 5: The dashboard

- **Queue page.** A panel above the table shows the current run: model, cap, status, the to-do list with its four states, and the summary at the end. The page refreshes every two seconds, so the list, the claims and the score change while it is open. Today it loads once.
- **Claim page.** A "Sections read" panel lists the parts of the manual and the wording the agent read. Steps are grouped by attempt, so a retry is easy to follow. The page also keeps refreshing while the claim is waiting, so it picks up a retry.
- **Instructions page.** Two read-only parts: running the queue and working a claim.
- "Left for a handler" uses Raspberry, the brand's alert color. The other states keep their colors.

Success criteria:

- [x] Vitest tests cover the to-do list in all four states, an item changing on the next refresh, a page with no run yet, the sections read, two attempts on one claim, and both sets of instructions
- [x] Dashboard coverage stays at 80% or more
- [x] In the browser, the three pages follow the brand in light and dark mode and work at phone width

## Phase 6: End-to-end tests, a live trial and the documents

- Playwright plays the agent's part through the API: a run capped at two, its list filling in and being ticked off, a claim that fails twice, the sections read, and both sets of instructions.
- Remove `e2e/tests/zz-shot.spec.ts`, a leftover that only saves screenshots to one developer's temp folder.
- Run the live trial: reseed, clear `MODEL_NAME` for that command only, and run with `--cap 5`. Reseeding clears the decisions now in the local database.
- Update the documents:
  - `docs/SPEC.md`: the manual moves out of "Not for now", decisions follow the manual and the wording, and the new state and the to-do list are described.
  - `docs/TECH_STACK.md`: the new model, the two agents and lookup by section.
  - `docs/STATUS.md` and `README.md`: what is built, and the commands for runs, caps and reseeding.
  - `AGENTS.md`: the agent commands, which still describe working in queue order.

Success criteria:

- [x] The Playwright tests above pass
- [x] The live run works five claims on the default model on its own, prints a summary, and leaves 20 claims waiting and none `in_progress`
- [x] During that run, the dashboard shows the list filling in and being ticked off, and each of the five claims shows its steps and the sections read
- [x] `ModelRuns` shows the trial's cost, time and number of correct claims, and these are reported with the results
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is
- [x] `npm run check` passes

## To confirm at review

The plan goes ahead with these choices unless you say otherwise.

1. **A claim left for a handler stays out of later runs.** The dashboard has no screen for a handler to decide a claim, and the brief does not ask for one. Handlers would decide these outside the platform for now.
2. **One run at a time.** Starting a second run stops the first, which is also how the system recovers from a crash.
3. **A failure counts across runs.** A claim that failed once yesterday and once today is left for a handler.
4. **Failed claims are retried in the same run**, and a retry does not use up the cap.
5. **The manual's version number is not stored on decisions.** Sections 13 and 14 of the manual ask for it on every decision record, but the brief does not mention it. It would be a small addition to phase 2.
