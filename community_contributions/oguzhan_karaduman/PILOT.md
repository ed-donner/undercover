# UnderCover Claims Pilot — Oguzhan Karaduman

- **Repo**: https://github.com/okaraduman/undercover
- **Branch**: https://github.com/okaraduman/undercover/tree/week1day3-oguzhan
- **Build plan**: [PLAN.md](./PLAN.md)
- **Status and how to run it**: [`docs/STATUS.md`](https://github.com/okaraduman/undercover/blob/week1day3-oguzhan/docs/STATUS.md)

## What I built

This is the Week 1 Day 3 pilot for UnderCover Travel Insurance, built from `docs/SPEC.md`. I planned it first, then built it in six phases. Each phase ended with every check passing, its criteria ticked, `docs/STATUS.md` updated and a commit. After the pilot I compared my build with Ed's `week1day3-end` and brought three of his ideas across (see [Compared with Ed's build](#compared-with-eds-build)).

| Step | Commit | What it added |
|---|---|---|
| Phase 1 | `e6b0673` The database, the seed and the read API | SQLite seeded from `data/`, and read operations for claims, policies, customers and handlers |
| Phase 2 | `8d2424d` The claim workflow and the payout rule | `start_claim`, `add_step`, `list_steps`, `decide_claim`, `pay_claim` and `sign_off_claim` |
| Phase 3 | `5a5771c` The UnderCover Agent | `create_agent` on OpenRouter, five tools and the `uv run -m agent` command line |
| Phase 4 | `beeaf89` The dashboard, the queue and the instructions | The brand, the queue page, the instructions page, and Playwright on its own servers |
| Phase 5 | `0114335` The claim page | The claim in full, the decision, the payment, the agent's steps live, and a handler's sign-off |
| Fix | `118ec3b` Steady the agent test and type the lifespan as an AsyncGenerator | A fix for a flaky test, and a replacement for a deprecated type |
| Phase 6 | `ea5e612` The real run, and fixes from it | The whole queue on the real model, and the fixes it turned up |
| After | `8512821` Refer less, leave the limit to the backend, and keep the queue going | Three changes from comparing my build with Ed's |

### Backend (`backend/`)
- FastAPI on SQLite, using the standard library's `sqlite3` and no ORM. The database is seeded from `data/` on first start, and `uv run -m backend.seed` resets it.
- The backend owns the claim's state: `waiting`, `in_progress`, `awaiting_sign_off` or `decided`. Each move is an `UPDATE ... WHERE status = <the state it needs>`, so a claim can't be started or decided twice.
- **The $1,000 rule lives in the backend.** Without a handler's sign-off, `pay_claim` returns 403 for a payout over $1,000. It also refuses any amount other than the approved payout. Exactly $1,000.00 pays straight away.
- A decision is final, and it has to be consistent: an approval needs a payout above $0.00, and a decline or a referral has a payout of $0.00.
- `GET /api/instructions` serves the agent's instructions with the policy wording added at the end. The dashboard shows the same text.
- Customers' contact details never leave the database, and nothing in `data/evals/` or `data/security/` is loaded.

### Agent (`agent/`)
- LangChain's `create_agent` on OpenRouter, using `openai/gpt-6-luna` at low reasoning, or the model in `MODEL_NAME`.
- It reaches everything through the API. Its tools are `get_claim`, `get_policy`, `get_customer`, `decide_claim` and `pay_claim`. When the backend refuses something, the tool gives the refusal to the model as text, so the run carries on instead of crashing.
- The entry point, not the model, starts the claim and records every tool call, tool result and message as a step, so those always happen.
- The instructions never name the $1,000 limit. The agent pays any approval and expects a refusal when a sign-off is needed, so the limit is set only in `data/company.json`.
- `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one. If a claim fails, the run reports it and moves on to the next. It ends with a count, such as `Done: 15 approved, 4 declined, 6 referred`.

### Dashboard (`dashboard/`)
- React and `react-router`, in the brand's fonts and colors, with light and dark modes that follow the system.
- A queue page with a count for each state, refreshing every two seconds.
- A claim page with the story, items, documents, policy, claim history, the decision with its reasons, the payment, and a timeline of the agent's steps. It refreshes every second. An approval over $1,000 shows a handler picker and a Sign off button.
- A read-only instructions page.

### Checks
- Python: ruff, pyright and pytest with a stub model. 44 tests, 99% coverage.
- TypeScript: prettier, eslint, tsc and vitest with a stubbed `fetch`. 24 tests, 98% coverage.
- Playwright: 6 tests covering the queue, a claim's page (the agent's steps arriving live, and a sign-off) and the instructions. The tests start their own freshly seeded backend on port 8010 and dashboard on port 5174, so they never touch the `npm run dev` queue.
- `npm run check` runs all of it. The pre-commit hook runs the Python and TypeScript checks on every commit.

## The real run

`uv run -m agent` worked all 25 claims on `openai/gpt-6-luna` without an error. This was before the changes from Ed's build.

| Outcome | Claims |
|---|---|
| Approved and paid straight away | 11, paying $3,928.00 in total |
| Approved over $1,000 and held for sign-off | 4: CLM-1003 ($3,750), CLM-1008 ($2,240), CLM-1011 ($1,110) and CLM-1021 ($1,053) |
| Declined | 4 |
| Referred to a handler | 6 |

So 15 of the 25 claims (60%) were finished with no handler at all. Four more needed only a handler's sign-off, and six needed a handler's judgment. The agent recorded 307 steps across the 25 claims.

What I saw:
- **The payout rule held in the live run.** The agent approved CLM-1003 for $3,750 and tried to pay it, even though its instructions said not to. The backend refused with a 403, and the claim waited for a handler.
- **Sign-off works end to end.** I signed off CLM-1011 as Dana Whitfield in the dashboard. It moved to Decided, with "Paid $1,110.00 … signed off by Dana Whitfield". That brings the total paid to $5,038.00, with three claims still waiting for sign-off.
- **The agent guesses ids.** In 15 of the 25 claims, its first move was to call `get_claim`, `get_policy` and `get_customer` all at once, guessing the policy and customer ids from the claim id. The backend answered 404, and the agent then read the real ids from the claim and carried on. No decision was affected, but the calls are wasted.
- **Two bugs that the stub tests couldn't find.** The agent approved CLM-1013 for $0.00, and the claim page stopped showing the steps the agent recorded after its decision. Both are fixed (see the takeaways).
- I haven't scored the decisions against the handlers' decisions in `data/evals/`.

## Compared with Ed's build

Once the pilot worked, I compared it with Ed's reference build on `week1day3-end`. The design and the size are the same: the same four states, the $1,000 rule in the backend, tools that call the API over HTTP, steps recorded as the agent works, three pages and sign-off. The test counts are close.

Ed's live run approved 17, declined 5 and referred 3, and held the same three big claims for sign-off (CLM-1003, CLM-1008 and CLM-1011). Mine referred twice as many.

**What I brought across** (`8512821`):
1. Guidance against referring too much. The instructions now say a large amount or an unusual story isn't a reason to refer: approve a claim the wording clearly covers, and decline one it clearly excludes.
2. The limit is out of the prompt. My instructions used to say "$1,000.00". Now they say a large payout needs a sign-off and that a refusal is expected. A test fails if the figure comes back.
3. The queue keeps going past a failed claim, then prints the counts. It exits with code 1 if any claim failed.

**What I left as it is, where Ed's build differs:**
- His plan had "an approval needs a payout above $0.00" from the start. I only found it in the live run.
- His runs each get a fresh thread id, which is saved on the claim and used by an in-memory checkpointer. Mine uses the claim id as the thread id with no checkpointer, so the id has no effect.
- His `get_claim_history` returns only the customer's earlier claims, as the spec words it. My `get_customer` returns the customer's record without contact details.
- His backend reads `data/` only when seeding, keeping the limit and the policy wording in the database. Mine reads `company.json` and `policy_wording.md` while it runs.
- His claim page stops refreshing when a claim doesn't exist and says "Claim not found". Mine keeps asking.
- He has more agent tests: a decline, a referral, and a check that each tool is named after a backend operation.

**Where mine does more:**
- Sign-off has its own table, with the handler's id, name and time. His stores only the handler's name on the payment.
- Steps keep the tool name apart from the content. His are formatted strings.
- The command line prints each claim's section and reasons, and whether it was paid.
- The claim page refreshes every second, against two seconds in his.

## Key takeaways

### The agent and its prompt
1. **Enforce business rules in code, not in the prompt.** The 403 in `pay_claim` is what makes the $1,000 rule true. In the live run the agent tried to pay $3,750 on CLM-1003 when its instructions told it not to. Nor can the agent approve $900 and pay $1,500.
2. **Keep configuration out of the prompt.** "$1,000.00" in the instructions was a second copy of the limit in `company.json`, and it would go stale if the limit changed. Now the prompt describes the rule without the number, and a test stops the figure from creeping back.
3. **The prompt shapes the decisions.** My agent referred 6 claims and Ed's referred 3. His instructions say plainly that a large amount or an unusual story is no reason to refer. I've added the same guidance. A fresh run will show whether it changes the numbers, and only scoring against `data/evals/` will show whether the change is better.
4. **Return refusals to the model as text.** The model sees why it was refused and carries on, and the run finishes cleanly.
5. **Put the policy wording in the system prompt.** The agent always has it. The long part of the prompt is the same for every claim, so the provider can cache it, and later claims cost less.
6. **Keep the model's job small.** It chooses what to read and what to decide. Starting the claim, recording steps and enforcing the limit are done in code.
7. **Read the agent's trace, not just its outcomes.** The step timeline showed the agent guessing ids in 15 of 25 claims, which the decisions alone never would. That's a candidate for the harness build.

### The backend
8. **Make impossible states impossible.** In the real run the agent approved CLM-1013 for $0.00 by mistake, then was refused when it tried to decline, because a decision is final. The fix went in the backend: an approval with no payout is now refused, as a decline or referral with a payout already was. CLM-1013 was reset, and the agent declined it on the second run. Ed's plan had this rule from the start. Asking which values make sense for each field while planning would have caught it.
9. **One failure shouldn't stop a batch.** The queue run used to stop at the first claim that couldn't start, and any model or network error ended the whole run. Now it reports the claim and moves on. It still exits with code 1 at the end, so a script can tell something went wrong.

### Testing and the build
10. **Some bugs only show up in a real run.** Stub-model tests proved the plumbing. But the real run showed the agent recording its payment and final message *after* the decision, when the claim page had already stopped polling for steps. The page now keeps polling its steps, and regression tests cover it.
11. **Give end-to-end tests their own servers and database.** Running checks never disturbs the queue you're watching in `npm run dev`. Telling Vite's watcher to ignore `dashboard/coverage/` stopped the checks from reloading an open dashboard.
12. **Flaky tests have causes.** Tools the model calls together run at once, so their results can arrive in either order. The agent test now allows for that instead of failing now and then.
13. **Compare with a reference build once yours works.** Building first put my own design choices to the test. The comparison afterwards was short and specific, and it gave me three cheap improvements.
14. **Expect surprises from the environment.** Docker Desktop held port 8001 on my machine, so the end-to-end backend uses 8010. Catching httpx's error didn't work in tests, because the FastAPI test client is built on `httpx2`, so `run()` raises its own `Refused` with the backend's reason. The Playwright MCP server stopped responding partway through the browser checks, so I finished them with the Playwright library directly.

## Known limits

- A claim whose run fails stays in progress until the next seed.
- The agent's decisions haven't been scored against the handlers' decisions in `data/evals/`.
- The changes from Ed's build haven't been tried on a real run yet.
- The agent often guesses the policy and customer ids before reading the claim. It recovers, but the calls are wasted.
- Not in the pilot: the claims manual, sign-in, real payments and messages to customers.
