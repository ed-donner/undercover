# UnderCover pilot: Ahmed Amr

My build of the Week 1 Day 3 pilot, from `docs/SPEC.md`. The plan it followed is in `PLAN.md` in this folder.

## What I did

I used Claude Code in VS Code. It wrote the plan, I reviewed it, and then it built the plan in six phases, one commit each:

1. The data and the read API: SQLite seeded from `data/`, served by FastAPI
2. Decisions, steps, payments and sign-off, with the backend enforcing the rules: a payout over $1,000 waits for a handler's sign-off, and nothing is paid before it
3. The agent and its seven tools, which call the backend's API only
4. The queue runner (`npm run agent`), which streams each agent step to the backend as it happens
5. The dashboard: the queue, a claim in full and the agent's instructions
6. A Playwright end-to-end test of a payment going through sign-off

After the pilot I added two changes of my own:

- A summary above the claims table: total, in progress, approved, declined and referred
- The brand's primary color changed from Sea Green to an orange like Claude's, in `docs/BRAND.md`

## Takeaways

- Planning before building pays off. Reviewing `PLAN.md` let me catch choices, such as which data files the agent uses, before any code existed.
- The backend, not the agent, enforces the rules that matter. The agent can try to pay any claim, but the API refuses a payout over the limit until a handler has signed it off.
- Small phases with their own checks and commits made the build easy to follow and easy to change afterwards.

## The code

https://github.com/ahmedamr-y/undercover
