# Human review

How to review UnderCover's code and fix what a review finds. Use it for every audit, code review and remediation, together with `docs/CODE_STANDARDS.md` (how to write the code) and `docs/PROCESS.md` (how to plan, build, check and commit). This guide doesn't repeat those rules; where they overlap, they win.

It is a living document. Section 10 says how to keep it current.

## 1. Verify first

A finding is a claim until the code proves it.

- Check every finding against the code as it is now and against the approved documents in `docs/`. Read the line it cites, then trace the path that reaches it.
- Reproduce it: a failing test, a script on a throwaway database, or a command and its output. A finding you can't reproduce is reported as a potential risk, not a bug, and is not fixed.
- Make sure a failing test fails for the reason you claim. One snapshot test first "failed" only because the table it wrote to didn't exist yet. Check the error, not just the red.
- A finding from another reviewer or another tool gets the same check. Agreement between two audits is not proof.
- If the specification or an approved plan says the behaviour is intended, it is not a bug. If you think the requirement itself is wrong, raise it with the student instead of changing it.
- A read-only audit changes nothing: no files, no database, no git state. Reproductions run on throwaway copies.

## 2. Classify before fixing

Give each finding one class and a severity, and fix only what the class calls for.

| Class | Meaning | Action |
|---|---|---|
| Bug | Reproduced wrong behaviour against the spec or plan | Fix, with a regression test that failed first |
| Test defect | A test that can't detect what it claims to | Fix the test; prove it can now fail |
| Potential risk | Plausible but not reproduced (Windows, real signals, real providers) | Report, with how to verify it |
| Technical debt | Works, but costs later changes: duplication, text matching, unnamed numbers | Fix when it causes or hides a bug, or when the file is touched |
| Style preference | A matter of taste | Mention at most; don't change |
| Missing requirement | Something the documents don't ask for | Not a defect; don't build it (see `AGENTS.md`) |

## 3. Code quality

- **KISS and YAGNI:** the simplest code that meets the documents. No layers, options or abstractions for a future that isn't in `docs/`.
- **DRY, for real:** remove duplication when the copies can drift apart and cause bugs. Two functions named `close_run` with different behaviour, and two ways of handling a claim's outcome, are what caused single-claim mode to crash where queue mode didn't. Similar-looking code with different jobs is not duplication.
- **One responsibility per function:** a function that builds a value and also decides policy, such as `_missed` deciding both "may the run finish" and "what was not reached", will be reused for the wrong job. Split the jobs, not the lines.
- **Cohesion and coupling:** the backend owns the rules; the agent asks and obeys. The agent talks to the backend through one client (`agent/api.py`). No business rule in the dashboard.
- **Abstractions earn their place:** add one only when it removes real duplication or a real class of bug, as `agent/api.py` replaced three copies of request handling. Otherwise use what exists.
- **Complexity:** ruff's limits apply. A function with many branches on the same flag usually hides two functions.
- **Names:** name every number that is a rule: limits, budgets, timeouts, lengths. Build messages from the constant (`STALE_SUMMARY` from `RUN_STALE_AFTER`), never by retyping its value.

## 4. Functional correctness

For each state change, ask:

- **State transitions:** which states may it move from and to? Is every other start refused with a clear code? Is the rule checked in the same transaction as the change?
- **Ownership:** who may make this change? Is ownership checked where the change is made, not only before?
- **Attempt correlation:** does this outcome belong to *this* attempt? A claim's decision counts as ours only if a `decided` event with our `thread_id` exists. Reading "the claim has a decision" is not enough: another worker may have made it.
- **Atomicity:** do a check and the action it guards happen in one transaction? Is a record of an operation written in the same transaction as its result? A read recorded in one transaction and returned from another can leave a read on record that never happened.
- **Consistent reads:** does a response built from several queries see one state? In SQLite, a read of several tables runs in one `BEGIN` transaction.
- **Concurrency:** what happens if two processes do this at once? The reseed race, a check in one step and the rebuild in another, let a run opened between them be dropped. Test with a second connection or thread holding the lock.
- **Idempotency:** what if the same request arrives twice? Interrupting a run, starting a claim and reading are safe to repeat; recording a decision and paying are not, unless the code reads first.
- **Data integrity:** is history kept when the current state moves on? A claim's `run_id` only says which run holds it *now*; `run_claims` and each event's `run_id` say which runs had it. Reporting must read the history, not the current pointer.
- **Complete evidence:** does the agent see everything the rules count? The repeat-claim rule counts every claim, "approved, declined or open", but the history once held only the seeded past claims, not the customer's earlier claims in the queue.
- **Reporting accuracy:** does each count mean exactly what its label says? "Not reached" once listed all 25 waiting claims for a run capped at 2. Test counts with exact values.

## 5. Recovery

For each call that crosses a process boundary, ask what happens when it fails *in each place*:

- **Lost response:** the request may have succeeded. Read the state back before retrying a write that isn't safe to repeat: release, decision, payment, finish, opening a run. Only reads and idempotent writes retry blindly.
- **Partial failure:** a decision saved but payment failed is not a failed claim. Keep what succeeded, report what didn't ("payment failed, decision kept") and don't undo it.
- **Stale workers:** a worker whose run was interrupted or recovered must stop. It must never report, pay or count another worker's work.
- **Recover before you count:** a number derived from state that recovery changes must be computed after recovery. The implicit queue cap once counted waiting claims before a stale run released its claim, so one claim was left out.
- **Run that won't close:** a run that can't finish is interrupted with an accurate summary, and finishing is never bypassed. Opening a run whose response was lost must not leave it running for 15 minutes.
- **Retries:** count only the attempt's own failures. A run that ended, or a setup error, is not a claim failure. Check that limits allow the retries the process promises: the queue call limit once ran out before every claim could be retried once.
- **Deadlines:** check them before work starts, not only between steps. The queue agent stops at its next model call once the budget is spent with claims still missed, not at its call limit; with nothing missed it may still tick off its list and finish.
- **Configuration errors:** a missing key, a bad key or an unknown model is found before any claim is taken, and ends the run without touching the claim. One setup mistake once moved a healthy claim to "left for a handler".
- **Masking:** an error in a cleanup handler must not hide the original error. Make cleanup tolerate the states it can meet, such as a run that already finished, and report its own failure without replacing the first one: a backend that was down during Ctrl-C once turned the interrupt into a connection error.

## 6. API quality

- **Invariants at the boundary that closes the work:** a rule the brief states ("a to-do list kept up to date") is enforced where the work is closed, not only where it is written. A run once finished with an empty or erased list because only unfinished items were refused.
- **Typed contracts:** request and response shapes are pydantic models on the backend and matching types in `dashboard/src/api.ts`. A change to one is a change to both.
- **Structured errors:** every refusal carries a stable `code` as well as its `detail`. Callers branch on the code. A client must not assume every 404 or 409 is the backend's JSON: a proxy's HTML page once surfaced as a JSON decoding error.
- **No logic on display strings:** never decide behaviour by matching English text, in the agent, the CLI or the dashboard. Rewording a message once could have silently stopped run-ending. The same goes for exit codes: derive them from typed outcomes, not from printed lines.
- **Consistent validation:** the same field gets the same type everywhere (`Text`, not `str`, so `""` is refused with 422 rather than misreported later).
- **Status words:** show users the status labels, never raw values like "needs_handler".

## 7. Test quality

High coverage shows that code ran, not that it's right. For each test, ask what bug would make it fail.

- **Meaningful assertions:** assert exact values and full lists, not `in` or "at least one". A membership check let the 25-claim "not reached" bug pass.
- **Assertions that can fail:** a check of "one decision per claim" counted rows in a table whose primary key is the claim ID, so it could never fail. Prove a new check can fail, for example with a throwaway patch that records each decision twice.
- **Fail first:** a regression test fails on the old code for the reason of the bug, then passes with the fix. A test that already passed is a characterisation test; label it so.
- **Negative and boundary cases:** refusals with their codes, caps of 1, empty queues, a claim from another run, duplicates, empty strings.
- **Intermediate states:** check state mid-run (live counts, a claim still in progress), not only at the end.
- **Fault injection:** lost responses (the server applied it, the client never heard), 5xx errors, provider rejections, spent deadlines, a run interrupted under a worker. In tests, wrap the app in an `httpx.MockTransport` that relays to the TestClient and alters one path.
- **Concurrency:** hold a write lock from a second connection or thread and check that the operation waits or refuses. For parallel tool calls, assert the state seen *between* the calls, not only the end state, and trace which call actually ran first: reordering calls in the script may not change the order they run in.
- **Mutate the right thing:** a mutation check must disable every rule that guards the behaviour. Loosening one rule while another still refuses proves nothing.
- **Through the real entry point:** test both CLI modes, not just the functions they call. Single-claim mode lacked the handling queue mode had because only queue mode was tested end to end.
- **Never weaken an assertion to pass.** If an expectation changes because the old one encoded a bug, make it stricter and say so in the report.

## 8. Remediation

1. **Root cause:** find why the defect was possible, not just where it showed. Several symptoms often share one cause, such as duplicated outcome handling or text matching.
2. **Minimal justified fix:** the smallest change that removes the cause, within the current architecture, spec and agent autonomy. No new features, dependencies or layers.
3. **Test first:** write the regression test, see it fail for the right reason, then fix.
4. **Verify:** run `npm run check`. Fix the problem, never the threshold.
5. **Review again:** re-read the changed code against sections 4 and 5. Fault-inject the new paths too: the first fix pass here missed lost responses on opening and finishing a run.
6. **Commit in logical increments** (backend, agent, docs), each checked, as `docs/PROCESS.md` says.
7. **Update the docs:** `docs/STATUS.md`, `docs/TECH_STACK.md` when a limit changes, and this guide.
8. **Report:** map each finding to its resolution and test evidence. Name what wasn't fixed, any deviation from an approved plan, changed assertions and why, and remaining risks. Say which findings you couldn't see first-hand.

## 9. Review checklist

Before signing off a change:

- [ ] Every finding was reproduced or labelled a potential risk
- [ ] Each state change checks state, ownership and rules in its own transaction
- [ ] Outcomes are tied to the attempt that produced them
- [ ] Every non-idempotent write is safe against a lost response
- [ ] Partial failures keep what succeeded and report what didn't
- [ ] Setup errors are caught before work starts and aren't counted as claim failures
- [ ] Deadlines and limits stop work promptly and allow the promised retries
- [ ] No behaviour depends on a display string
- [ ] Counts and summaries are tested with exact values
- [ ] Every new check was shown to be able to fail
- [ ] Both CLI modes and the dashboard cover the change
- [ ] No feature, dependency or layer beyond the documents
- [ ] Deviations from approved plans are reported, not hidden
- [ ] `npm run check` passes and `docs/STATUS.md` is current

## 10. Keeping this guide current

After every review and remediation cycle:

- Add each newly *validated* lesson as a concrete check in the section it belongs to, with the example that taught it. Unverified suspicions don't go in.
- Refine a rule that proved wrong or too broad rather than adding an exception beside it.
- Merge duplicates and remove rules already covered by `CODE_STANDARDS.md` or `PROCESS.md`.
- Add a line to the log below.

### Log

- 2026-12-22: harness build (`feat/presidio-deepseek-500-limit`). Three defects found during `npm run check`, all fixed before commit. (1) Module-level type alias before import block violated ruff's import ordering rule; fixed by moving the alias after all imports. (2) `GET /api/runs/current` used `ORDER BY created_at DESC` — two runs created in the same second returned the wrong run; fixed with `ORDER BY rowid DESC`, which is always strictly ordered. (3) Optional fields (`= None` defaults) on `RunIn.cap` and all three `RunItemUpdate` fields broke the `test_no_operation_has_optional_inputs` contract check; removed all defaults so every field is required. These match the checks in sections 2 (classify before fixing), 4 (consistent reads) and 6 (typed contracts: no optional inputs at the boundary).
- 2026-12-07 (second pass): remaining Codex findings. Added the checks on complete evidence, recovering before counting, enforcing an invariant where work closes, non-JSON refusals, cleanup that masks errors, the intermediate state of parallel calls, and mutating every guarding rule.
- 2026-12-07: code-quality audits of the harness (`de91a0d`) and their remediation (`541d877` to `a846ed2`). Added the checks on attempt ownership, lost responses, setup errors, run membership, consistent reads, the reseed race, structured error codes, exact counts, checks that can fail, and fault injection.
