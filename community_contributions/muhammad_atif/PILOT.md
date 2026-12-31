# UnderCover claims pilot: Muhammad Atif

- My build: https://github.com/atifkhan77/undercover_Atif/tree/week1day3-atifkhan77
- My plan: [PLAN.md](PLAN.md)

## What I did

I directed Claude Code with Claude Opus 5.6 to plan and build the Week 1 Day 3 pilot in six phases. I then asked for a code review and had the problems it found fixed.

- **Backend:** FastAPI and SQLite. It blocks any payout over $1,000 until a handler signs off, and a payment must match the approved payout, once.
- **Agent:** five tools, each tied to the claim it is working on. It reaches everything through the backend's API and has no tool for signing off.
- **Dashboard:** the queue, a page for each claim with the agent's steps as they happen, sign-off, and the agent's instructions.

## Results

I ran the full queue with `openai/gpt-6-luna` at low reasoning effort:

| Outcome | Claims | Amount |
|---|---|---|
| Approved and paid | 12 | $3,999.00 |
| Approved, waiting for sign-off | 4 | $8,193.00 |
| Declined | 5 | |
| Referred | 4 | |

I haven't scored these against the handlers' decisions, so I don't know the accuracy yet. All 75 tests pass, and none of them calls a model.

## What the review found

All 65 tests passed before the review, and it still found seven problems. Most were about runs that fail partway:

- One model error stopped the whole queue. Now the failure is reported and the next claim runs.
- A run that was cut off left its claim in progress for good. Now `uv run -m agent.recover CLM-1002` recovers it.
- The agent could approve a claim and never pay it. Now the run pays any approval within the limit as it ends.
- An old run could change a claim that a newer run was working on. Now the backend refuses it.
- The dashboard showed old data as if it were live when the backend was down. Now it says so.
- Sign-off stayed unusable if the list of handlers failed to load once. Now it retries.
- On Windows, each connection to `localhost` took about 2 seconds, against 0.04 seconds for `127.0.0.1`.

## Takeaways

- Put the rules that matter in the backend. A model can ignore an instruction, but it can't get past a check in the API.
- Passing tests are not a review. The tests covered runs that worked, and the bugs were in runs that stopped halfway.
- Don't rely on the model to take the last step. If a payment has to follow an approval, the code should make sure it does.
