# PILOT: Week 1 Day 5, from pilot to harness

- **Author:** Ahmed Elhawary
- **Email:** Ahmad.hwry@gmail.com
- **Repo:** https://github.com/AhmedHawary1986/MyUnderCover

This file sums up the changes described in the four documents in this folder:

| File | What it is |
|---|---|
| `HARNESS.md` | The brief: get the UnderCover Agent ready for harder claims |
| `PLAN_HARNESS.md` | The six-phase plan that builds the brief |
| `HUMAN_REVIEW_HARNESS.md` | A human code review of the result, and the fixes it asks for |
| `PROCESS.md` | The working process: checks, planning, implementing, reviewing and rules |

---

## 1. HARNESS.md: the brief

The agent goes from one claim at a time, with the code organizing the work, to running the whole queue on its own.

1. **One run works the whole queue.** The agent chooses the order and finishes with a summary for handlers. A run can be capped (for example `--cap 5`) or run on one named claim.
2. **A to-do list you can watch.** The agent plans as a to-do list (to do, in progress, done, left for a handler), shown on the dashboard's queue page.
3. **A fresh helper per claim.** The queue agent hands each claim to a subagent with a clean start, which reports back in one line. Every step is still recorded on the claim.
4. **The claims manual is looked up by section.** The agent reads only the sections of `data/claims_manual.md` and the policy wording it needs, and the claim page shows what it read. `docs/SPEC.md` no longer lists the manual as "Not for now".
5. **Failures are fixed automatically.** One bad claim never stops the run or stays stuck in progress. A first failure sends the claim back to the queue, a second leaves it for a handler, and no claim is decided or paid twice. The agent checks for missed claims before it finishes.
6. **New default model:** `deepseek/deepseek-v4.1-flash` on OpenRouter with low reasoning effort. `MODEL_NAME` still overrides it.
7. **Readable instructions.** Queue and claim instructions are written from the wording and manual, never from `data/evals/`.

**Unchanged:** the rules in `docs/SPEC.md` (including sign-off over $1,000), the tech stack with no new agent framework, and tests that never call a live model.

---

## 2. PLAN_HARNESS.md: the plan

**Approach:** same stack. The agent decides; the backend guarantees the cap, retry limit, one decision and one payment per claim, and the $1,000 rule. Two agents (`QueueAgent` and `ClaimAgent`) run in one program. Progress lives in the database. Documents are looked up through a contents page of 26 numbered sections.

**New claim state:** `needs_handler` ("Left for a handler"), reached after two failures.

| Phase | Changes |
|---|---|
| 1. Green checks and documents by section | `.gitattributes` for LF endings (fixes CRLF failures on Windows); new default model; section endpoints (`/api/documents/sections`, `/sections/{id}`); `GetClaimFile` without earlier steps; full customer claim history; `npm run reseed` |
| 2. Runs, to-dos and failures in the backend | `ModelRun` gets cap, status, finish time and summary; new `TodoItem` table; `FailedAttempts` and `needs_handler` on claims; `StartClaim` enforces the cap and run; `RecordDecision` accepts only the current attempt (409 otherwise); new run and `FailClaim` endpoints |
| 3. Helper for one claim | `ClaimAgent` reworked with a new conversation per attempt; `read_section` tool and `section_read` steps; new `claim_instructions.md`; failure handled in one place; old short wording removed |
| 4. Queue agent | Five tools (`list_waiting_claims`, `add_todo_items`, `update_todo_item`, `work_claim`, `get_todo_list`); a check for missed claims in both the instructions and the code; a higher tool-round limit; `queue_instructions.md`; `--cap N` and single-claim commands |
| 5. Dashboard | Queue page shows the live run and to-do list (refreshed every 2 s); claim page shows "Sections read" and steps grouped by attempt; instructions page has two parts; Raspberry color for "Left for a handler" |
| 6. End-to-end, live trial and docs | Playwright tests; leftover `zz-shot.spec.ts` removed; live trial capped at 5; `SPEC.md`, `TECH_STACK.md`, `STATUS.md`, `README.md` and `AGENTS.md` updated |

Every success criterion in all six phases is ticked off.

**Choices to confirm at review:** handler claims stay out of later runs; one run at a time; failures count across runs; retries happen in the same run and do not use up the cap; the manual's version is not stored on decisions yet.

---

## 3. HUMAN_REVIEW_HARNESS.md: the code review

The review found the harness code unfit for a PR and asked for these fixes:

1. **Hard-coded URLs and mixed error handling.** There are over 20 hard-coded URLs across `AgentRunner.cs`, `QueueAgent.cs` and `ClaimAgent.cs`, failures are handled in several different ways, and a raw `HttpClient` is passed down the chain.
2. **Classes mix their jobs.** API calls, orchestration and business rules are mixed together, with duplicated private response records. Fix: add a typed API client (`UnderCoverApiClient`) that holds every backend call, its records and the base URL.
3. **The harness is mixed with domain code.** Move the harness into `Harness/` and the tools into `Tools/` as ordinary methods. Pass state through a `RunContext` in an `IServiceProvider` given to `ChatClientBuilder.Build(services)`, not through local functions that capture state.
4. **The instructions are scripts.** `claim_instructions.md` and `queue_instructions.md` are step-by-step workflows. Rewrite them as goals.

**Asked for:** confirm the issues and how they got through; fix them; look for the same problems in the backend and dashboard; rerun `npm run check`; update `PROCESS.md`, `CODE_STANDARDS.md` and `STATUS.md` so this cannot happen again.

---

## 4. PROCESS.md: the updated process

- **Setup and checks:** `dotnet restore` and `npm install` (which installs a pre-commit hook). `npm run check` runs .NET format, build with warnings as errors, xUnit with 80% coverage, ESLint, Prettier, tsc, vitest with 80% coverage, and Playwright.
- **Planning:** write phases (usually 5 or 6) with the code layout checked against `CODE_STANDARDS.md` and success criteria as checkboxes, then stop.
- **Implementing:** for each phase: build with tests, check the criteria, review the diff, tick off the criteria, update `STATUS.md` and commit.
- **Reviewing (new, from the code review):** before every commit, read the whole diff as a strict reviewer and ask:
  - Does each class do one thing, described without "and"?
  - Is anything duplicated: a URL, a record, a status or a conversion?
  - Is every failure handled the same way, with none ignored?
  - Is domain code in the harness, or a tool outside `agent/Tools/`?
  - Do the instructions give a goal, or have they become a script?
  - Would I approve this PR?

  Any "no" is fixed before the commit. A new kind of problem gets a rule in `CODE_STANDARDS.md` and, where possible, a check in `ArchitectureTests.cs` or `eslint.config.js`.
- **Rules:** tests use stub models; never lower a threshold to get green; never `--no-verify`; never push; run live trials capped at 5 on a separate database; don't open `data/evals/` unless asked; everything must work on Windows.
