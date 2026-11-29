# UnderCover pilot - Shalin Shah

My Week 1 Day 3 build of the pilot, built with Claude Code on Claude Opus 5.5 from the documents in `docs/`, following the plan in [PLAN.md](PLAN.md): six phases, every success criterion checked and ticked.

## What it does

- **Backend:** FastAPI and SQLite. Every operation has an `operation_id`, a one-line docstring and no optional inputs. Claims move through waiting, in progress, waiting for sign-off and decided. `pay_claim` refuses a payout over $1,000 until a handler with authority signs off, and the sign-off releases the payment.
- **Agent:** `create_agent` on OpenRouter. It fetches its instructions from the backend, reads the claim, policy, claim history and policy wording through the API, decides, and pays an approval. Every tool call, result and message is recorded as a step. The customer's address, phone and date of birth are left out of what it sees.
- **Dashboard:** the queue with each claim's status, decision and payout; each claim in full with the agent's steps updating live, a Run agent button and a sign-off panel; and the agent's instructions, read only.
- **Checks:** 48 pytest tests (99% coverage), 23 vitest tests (100% statements) and 6 Playwright tests. The Playwright tests run against their own backend and database on other ports, so they never touch the dev data.

## Results on the queue

With `openai/gpt-6-luna` on the 25 claims: 15 approved, 6 declined, 4 referred. All 13 approvals of $1,000 or less were paid; the two over $1,000 waited for sign-off. I haven't scored them against `data/evals/` yet.

## What I learned

- **Put the rule in the backend, not the prompt.** The agent approved $3,750 on CLM-1003 and tried to pay it. The backend refused, and the claim waited until I signed off in the dashboard.
- **Bug: Run agent did nothing.** FastAPI runs background tasks before the request's database connection commits, so the agent's first write hit "database is locked" and the claim fell back to waiting. `run_agent` now commits before handing over, and a test that failed before the fix passes after it.
- **The agent guessed ids.** It called `get_policy` with the claim id before reading the claim. The instructions now say to read the claim first.
- **Windows:** stopping `npm run dev` can leave uvicorn's reload worker serving port 8000 with old code. Check the port before trusting what the dashboard shows.

## My extra

A Decision column in the queue, so handlers see what was decided and for how much without opening each claim.

## My repo (fork)

https://github.com/iam-shalin-shah/undercover/tree/week1day3-ss
