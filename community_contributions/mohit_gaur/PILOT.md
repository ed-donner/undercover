# UnderCover pilot: Mohit Gaur

My build of the Week 1 Day 3 pilot, from `docs/SPEC.md`. I built it with Claude Code as my coding agent: it wrote the plan, I reviewed and changed it, and then it built and checked each phase. The plan it follows is [PLAN.md](PLAN.md) in this folder.

**Status:** all six phases are built and every check passes. **The full run of the 25-claim queue on real models is still pending.** My OpenRouter credit ran out partway through, so only three claims, CLM-1001 to CLM-1003, have been decided by a live model so far (see below).

## The code

- Branch: [`week1day3-mohit`](https://github.com/mohitgaur2/undercover/tree/week1day3-mohit) on my fork, [mohitgaur2/undercover](https://github.com/mohitgaur2/undercover)
- Tip of the branch: `91da71f`, one commit for each phase plus three fixes that real runs turned up

## What it does

- **Backend** (FastAPI and SQLite): seeds the claims, policies, customers and handlers from `data/`, and never reads `data/evals/`. The backend enforces the rules, not the agent:
  - a payout can't be more than the amount claimed
  - $1,000.00 is paid straight away, and $1,000.01 waits for a handler's sign-off
  - only a handler allowed over the limit can sign off
  - `pay_claim` refuses a payout that's waiting for sign-off, even when the agent asks for it
- **UnderCover Agent** (LangChain's `create_agent` on OpenRouter): six tools, all calls to the backend's API. It reads the claim, the policy, the customer's claim history (without contact details) and the policy wording. Then it approves, declines or refers the claim with a payout, two or three sentences of reasons and the policy section. Each tool call, result and reply is saved as a step.
- **Failed runs:** if a run ends without a decision, or errors, hangs or is interrupted before one, the claim goes back to waiting. The command line says so and prints the command to run it again. If an error comes after the decision, the decision stands.
- **Dashboard** (React, Vite and TypeScript, in the brand, light and dark mode): the queue with a count for each state; each claim in full with the agent's steps appearing live; sign-off for payouts over $1,000.00; and the agent's instructions, read only.

## How to run it

```bash
git checkout week1day3-mohit
uv sync
npm install
npm run dev                  # backend on port 8000, dashboard on http://localhost:5173
uv run -m agent              # in a second terminal: work every waiting claim, in queue order
uv run -m agent CLM-1001     # or work one claim
uv run -m backend.seed       # put every claim back to waiting
npm run check                # every check
```

It needs `OPENROUTER_API_KEY` in `.env`. The agent uses `openai/gpt-6-luna` with low reasoning effort, or the model in `MODEL_NAME`, such as `openrouter/free`.

## Test results

`npm run check` at `91da71f` (the last commit changed only docs):

| Check | Result |
|---|---|
| Python: ruff, pyright | clean |
| pytest (backend and agent, stub models only) | 42 passed, 97.8% coverage |
| TypeScript: Prettier, ESLint, tsc | clean |
| Vitest (dashboard) | 19 passed, 99.3% statement coverage |
| Playwright end to end | 4 passed |

The Playwright tests run on their own backend (port 8001) and database, so they never touch the queue behind `npm run dev`. After I fixed a race in sign-off, they passed five runs in a row.

## Runs on real models

| Claim | Model | Outcome |
|---|---|---|
| CLM-1001 | `openai/gpt-6-luna` | Approved $420.00 under Section 3, Trip Delay. The credit ran out before it could pay |
| CLM-1002 | `openrouter/free` | Approved $580.00 and paid, under Sections 5 and 10 |
| CLM-1001 | `openrouter/free` | On the partial queue run: approved $420.00 and paid |
| CLM-1003 | `openrouter/free` | On the partial queue run: approved $3,750.00 and left waiting for sign-off, with no payment |

On the partial queue run, CLM-1002 stopped without a decision and went back to waiting, as it should. Then the run hung on CLM-1004. A reseed of the database later cleared these results, so the run's log is the record.

**Pending:** the full run of all 25 claims. Neither model got through it. The paid model ran out of credit, a run on `openrouter/free` hung on CLM-1004 and was stopped, and a second try was cut short when the database was reset under it. The decisions haven't been compared with the handlers' decisions in `data/evals/` yet either. That's for a later day.

## Known gap

An approved claim of $1,000.00 or less can end up decided but unpaid, with nothing that picks it up again:

- `decide_claim` marks the claim decided as soon as the agent approves it, before any payment.
- If the run then fails, the decision stands and the claim isn't put back to waiting. `uv run -m agent` only works waiting claims, `start_claim` refuses a decided one, and the dashboard has no button to pay it.
- The same happens without any error, if the agent approves and never calls `pay_claim`. The run counts as a success, and only the missing "and paid" in its summary line gives it away.

The dashboard does show "Not paid yet." on such a claim. Payouts over $1,000.00 aren't affected, because the handler's sign-off makes the payment. This is what happened to CLM-1001 on the paid model.

## Bugs that real runs found

Each one is fixed and has a test.

- The command line crashed when an error came after a decision. Now the decision stands and the error is reported.
- A hung model call would have stalled the whole queue. Model calls now time out after 120 seconds, and Ctrl+C puts the claim back to waiting.
- A claim reset during a run crashed the command line. Now any run that ends without a decision counts as failed.
- In dev mode, the handler list for sign-off loaded twice, which could undo the handler you'd picked.

## Takeaways

- Reviewing the plan before any code caught four missing edge cases: the exact $1,000.00 limit, a run that ends without a decision, a payout above the amount claimed, and a sign-off by a handler who isn't allowed over the limit.
- The rules belong in the backend, not in the prompt. The prompt tells the agent the rules, but the backend refuses anything that breaks them, whatever the model does.
- Real runs found bugs that the stubbed tests did not: a model call that hung, an error after a decision, a claim reset mid-run and a race in sign-off.
