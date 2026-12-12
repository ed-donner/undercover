# Week 1 Day 3: my pilot

Ahmed Mossad

## What I did

I asked Claude Code to plan the pilot from the spec, then had it build all six phases. The result is a FastAPI and SQLite backend, a dashboard for the handlers, and an agent with five tools that runs from the command line.

My OpenRouter account had no credits, so the default model stopped partway through its first claim. I used `openrouter/free` instead, on four claims:

| Claim | Agent's decision | Result |
|---|---|---|
| CLM-1001, canceled flight | Approve, $420.00 | Paid |
| CLM-1002, lost suitcase | Approve, $580.00 | Paid |
| CLM-1003, fractured wrist | Approve, $3,750.00 | Held for sign-off |
| CLM-1004, delayed bag | Approve, $186.00 | Paid |

I haven't run the full queue or scored the agent against the handlers' decisions, so this shows that the pilot works, not how accurate it is.

## What I noticed

- **The $1,000 rule belongs in the backend.** The payment is refused until a handler signs off, whatever the model tries. A test with a stub model that tries to pay $1,500 confirms it.
- **Instructions aren't enforcement.** The agent is told to give its reason in two or three sentences, and the free model wrote more on three of the four claims.
- **Small wording changes matter.** On its first run, the agent guessed the policy and customer ids before it had read the claim. The backend refused, the agent recovered, and I had the instructions say where the ids come from.
- **The free route works, slowly.** A claim takes about a minute, and the daily request limit rules out running all 25 claims in one go.
- **The spec has gaps.** A handler can sign off a payout but can't turn one down, and nothing closes a referred claim. I'd take both back to the head of claims.

## What I'd do next

Run all 25 claims and score them, work out the payout in code, and enforce the length of the reason.

## Repo

https://github.com/AMOSAD0/undercover/tree/week1Day3-AhmedMossad

The plan is in [docs/PLAN.md](https://github.com/AMOSAD0/undercover/blob/week1Day3-AhmedMossad/docs/PLAN.md).
