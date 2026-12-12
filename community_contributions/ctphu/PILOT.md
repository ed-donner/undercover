# Week 1 Day 3: my pilot

ctphu

## What I did

I asked Claude Code to plan the pilot from the spec and read through the plan before saying go. Before building, it found three problems in my Codespace: ruff was picking up another student's project in `community_contributions/`, Chromium was missing the system libraries Playwright needs, and the Playwright MCP server wasn't set up. I approved the first two fixes, and the browser checks were done with Playwright scripts instead of the MCP server. Then it built all six phases, one commit each. The plan is in [PLAN.md](PLAN.md).

Afterwards I had Claude Code make the agent read `OPENROUTER_BASE_URL` and `OPENROUTER_MODEL` from `.env`, with OpenRouter and `MODEL_NAME` as the fallbacks. The product only talked to OpenRouter before, and now it can use any OpenAI-compatible endpoint. I'm using Qwen 3.8 Flash.

## What I noticed

My OpenRouter key had no credit, so GPT-6 Luna stopped with a 402 after four calls. I switched to `MODEL_NAME=openrouter/free`, and that hit the free tier's limit of 50 requests a day partway through CLM-1005. So only CLM-1001 to CLM-1004 were decided, CLM-1005 was left in progress, and the other 20 are still waiting.

The rules held. CLM-1003 was approved at $3,750 and is waiting for sign-off, unpaid. The three smaller approvals (CLM-1001 at $420, CLM-1002 at $580 and CLM-1004 at $186) were paid, each with reasons and a policy section.

The live steps work: on CLM-1002 the steps and the status badge updated on the claim page without a reload.

Four claims is too few to say much about the decisions. All four were approvals, so I haven't seen a decline or a referral yet.

## What I'd change

I'd sort out the model before the build: a key with credit, or a model with enough requests to work 25 claims. Now that the agent can use another endpoint, the next step is to rerun CLM-1005 and the rest of the queue. I'd also set up the Playwright MCP server first, so the browser checks are done the way the process asks.

## Repo

https://github.com/ctphu/undercover/tree/week1day3-ctphu
