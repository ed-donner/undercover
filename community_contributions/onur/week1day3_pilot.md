# My claims pilot (Week 1 Day 3)

By Onur. Code: [week1day3-onur](https://github.com/eig-aieng/undercover/tree/week1day3-onur)

I directed Claude Code to plan and build the UnderCover pilot in six phases: a FastAPI and SQLite backend, a LangChain agent, and a React dashboard. The agent runs on `openai/gpt-6-luna` through OpenRouter.

## What it does

- The agent reads a claim, the policy and the claim history, then approves, declines or refers it using the policy wording alone.
- The dashboard shows the queue, each claim in full, and the agent's steps as they happen.
- The backend refuses any payment over $1,000 until a handler signs off. The agent tried to pay $3,750 on CLM-1003 and was blocked.

## Same agent, same claims, different decisions

I ran the full queue twice without changing anything. Five of the 25 decisions changed:

| Claim | First run | Second run |
|---|---|---|
| CLM-1002 | $580 | $450 |
| CLM-1010 | Refer | Decline |
| CLM-1020 | Refer | $240 |
| CLM-1023 | $61 | Refer |
| CLM-1025 | $71 | Refer |

On CLM-1002, the second run forgot the $50 deductible. The backend enforced the sign-off rule but had no way to catch the arithmetic.

I have not scored either run against the handlers' decisions yet.

## What I took away

- **New to me:** running an agent on a model through OpenRouter, and building it with Claude Code.
- **One good run proves little.** Rules that must hold belong in code, not in the instructions.
- **Next:** adapt the branding document to my own company's brand, so that future builds follow it from the start.
