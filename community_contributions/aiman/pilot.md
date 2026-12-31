# UnderCover pilot, by Aiman Kandakji

My own build of the Week 1 Day 3 pilot, made with Claude Code.

- Code: https://github.com/aimank2/undercover/tree/week1day3-aiman
- Plan for the second round: [PLAN.md](PLAN.md)

## What I built

- A FastAPI and SQLite backend that serves the records, enforces claim states and requires sign-off for payments over $1,000
- A command line agent that works the claims queue
- A React dashboard with the queue, each claim's agent steps, sign-off and the instructions

In a second round I moved the screens to shadcn/ui, added run history and reset buttons, and added a scoring command with a chart of intelligence against cost for each model.

## Results

A match means the same decision and the same payout as the handler.

| Model | Claims matched | Average time per run |
|---|---|---|
| openai/gpt-6-luna | 16 of 25 | 9 seconds |
| openrouter/free | 10 of 10 | 45 seconds |

All 41 gpt-6-luna runs together cost under 2 cents. The free model only covered 10 claims, so its score cannot be compared with a full run.

## Takeaways

- Writing and reviewing a plan first, then building in phases with checks, made the agent's work much easier to follow.
- Rules that must hold, such as sign-off, belong in the backend and not only in the agent's instructions.
- Keeping the handlers' answers outside the app means the agent cannot see them, so the score is worth something.
- The agent only has the policy wording, without the claims manual. That is a likely reason it differs from the handlers, and something to test next.
