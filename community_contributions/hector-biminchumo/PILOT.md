# UnderCover claims pilot: Hector Biminchumo

- **My build:** https://github.com/hectorbiminchumo/undercover/tree/week1day3-hector
- **The plan it followed:** [PLAN.md](./PLAN.md)

## What I did

I directed Claude Code to plan the pilot from `docs/SPEC.md`, reviewed the plan, then had it build the pilot in six phases with a commit for each.

In the review I settled three questions:

- The screens show the agent's work, and the agent starts from the command line
- If a handler disagrees with a large payout, the claim stays unpaid and waiting
- Scoring against the handlers' decisions is left out of the pilot

What came out of it:

- **Backend** (FastAPI, SQLite): holds the records, moves each claim from the queue to a decision, and enforces the $1,000 rule
- **Agent** (LangChain `create_agent`, `openai/gpt-6-luna`): five tools that call the backend, with each step recorded as it happens
- **Dashboard** (React): the queue, a page for each claim with live steps and the sign-off, and the agent's instructions, read only

## Results

The agent worked all 25 claims in about two minutes:

| Decision | Claims |
|---|---|
| Approved and paid | 11 |
| Approved, held for a handler's sign-off | 3 |
| Declined | 4 |
| Referred | 7 |

Six claims had an expected answer worked out from the policy wording before the run, and five matched. I haven't measured accuracy against the handlers' own decisions.

## My takeaways

1. **Put the rules that matter in the backend, not the prompt.** The API refuses any agent payment over $1,000, whatever the model does. Only the sign-off can release one, and the agent has no tool for it.
2. **Give the agent as little reach as possible.** Its tools take no claim ID, so a mistake or a misleading customer story can't lead it to pay a different claim.
3. **Write down expected answers before the run.** The one mismatch was CLM-1004: the agent pays $74.00, not $186.00, because it doesn't count a dress as "essential clothing". The policy doesn't define the term, so I left the instructions alone instead of adding a hint for one claim.
4. **Plan for runs that don't finish.** With `openrouter/free`, two of four test runs stopped early. An unfinished claim goes back to the queue, so a claim marked decided is always complete.
5. **An agent only knows the rules it's given.** The claims manual was out of scope, so the agent paid a customer's third claim in 12 months, which the manual says to refer.
