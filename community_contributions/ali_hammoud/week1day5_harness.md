# Week 1 Day 5: the harness on Claude Haiku 5.5

My build of the agent's harness from `docs/HARNESS.md`, starting from `week1day5-start`. The code is on my fork: https://github.com/alihammoud17/undercover/tree/ali_hammoud-harness

## What I built

I followed the usual two steps. First Claude Code wrote the plan in `docs/PLAN_HARNESS.md`, I reviewed it, then it built the six phases with a commit for each:

1. The policy wording and the claims manual split into numbered sections, with `get_contents`, `search_documents` and `read_section` in the backend.
2. Runs with a cap, a to-do list per run, and `release_claim`, which puts a claim that failed before its decision back in the queue. After two failures the claim is left for a handler.
3. The claim agent: a fresh `create_agent` per claim with eight tools. It looks up the sections it needs before it decides, and records each one it reads.
4. The queue agent: it plans the run as a to-do list and hands each claim to a claim agent through `work_claim`. The code around it enforces the cap, releases claims a crashed run left in progress, and reminds the agent up to three times about claims it missed.
5. The dashboard: the current run's to-do list and summary on the queue page, what the agent read on each claim page, and both sets of instructions on the instructions page.
6. A live run and the documents brought up to date.

## What I changed in the plan

- **The model.** The brief uses DeepSeek through OpenRouter. I switched to `claude-haiku-5-5` from Anthropic at low effort, through LangChain's `ChatAnthropic`, with `ANTHROPIC_API_KEY` in `.env`. I changed this in `HARNESS.md`, the plan and `TECH_STACK.md` only, and left the labs alone. `MODEL_NAME` still overrides it.
- **Prompt caching.** `AnthropicPromptCachingMiddleware` on both agents. The instructions and tool definitions are the same on every call, so most of the input comes from the cache. That is the main reason the runs were so cheap.
- **A budget.** I told it not to spend more than $0.50 on live runs during the build, to track every run in `docs/STATUS.md`, and to stop and ask before going over.
- **Two fixes from the first live run.** The agent sent `record_decision` and `pay_claim` in the same turn. They ran in parallel, the payment reached the backend before the decision was saved, and an approved $420 claim was left unpaid. The claim instructions now say to record the decision on its own and then pay. As a safety net, the harness pays an approval under the limit that the agent left unpaid, and records a step saying so.

## Results

`uv run -m agent --limit 5` on a freshly seeded queue, after the fix:

| Claim | Outcome |
| --- | --- |
| CLM-1001 | approve $420.00, paid |
| CLM-1008 | approve $2,240.00, waiting for sign-off |
| CLM-1011 | approve $1,150.00, waiting for sign-off |
| CLM-1018 | refer |
| CLM-1010 | decline |

It took about two minutes. The other 20 claims stayed waiting and none was left in progress. Every claim read between two and six sections of the manual before deciding, and the to-do list filled in live on the dashboard.

The whole build spent $0.0324 on the model: one single-claim run and two five-claim runs. The second five-claim run had 266,141 tokens in, 212,265 of them cached, and 12,925 out, for $0.014.

`npm run check` passes: 81 Python tests at 99% coverage, 31 dashboard tests and 7 Playwright tests. The tests never call a model; they use a stub.

## What I'd still change

The queue agent's summary said "Approve: 2" even though it listed all three approvals. The claim lines and the records were right, so only the model's arithmetic was off. Next time I'd have the code build the tally for the summary instead of the model. I also haven't scored these decisions against the answer key yet.

The main thing I took away: the harness matters more than the model. The cap, releasing failed claims, the missed-claims check and the payment safety net are all plain code, and they're why a small, cheap model could work the queue without a person watching.
