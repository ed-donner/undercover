# Week 1 Day 2: the cheapest model for the claims agent

Rodney Reed

**The challenge:** with a goal of at least 15 / 25 correct consistently, using the agent, what is the cheapest model you can find?

**The answer: `upstage/solar-mini-4-5` at `low` reasoning.** It scored 16, 17 and 17 on the queue for **$0.0030 a run** of 25 claims, about 60% less than Luna at `low` ($0.0073 a run). On the held-out set it scored 17, against Luna's 19.

The agent is the lab's own, unchanged: the same tools, system prompt and scoring. Only the model changes.

## How I read the challenge

- **Correct** is the lab's `is_right`: the decision matches the handler's and the payout is within a dollar.
- **Consistently** means a model is judged on its worst of 3 runs.
- **Cheapest** means the cost OpenRouter actually charged, not the list price.

## The method: screen, then confirm

1. **Discover.** From OpenRouter's public model list, keep the models that support tool calling. Leave out `:free`, `:batch` and `:tee` variants, `-vl` vision versions and `~` aliases. Estimate each model's cost a run from its list prices, keep those cheaper than Luna, and screen the 12 cheapest.
2. **Screen.** One run each on the 25-claim queue. A run stops once 11 claims are wrong, because 15 is then out of reach, so a weak model costs a fraction of a cent to rule out.
3. **Confirm.** Two more runs for each model that passed, and three runs of Luna as the baseline.
4. **Rank** the models whose worst run is 15 or better by mean cost a run.
5. **Check** the winner and Luna on the 25 held-out claims, which nothing was chosen on.

The whole sweep cost $0.28.

## Results

| Model | Queue runs | Worst | Cost a run | Seconds a claim | Held-out |
|---|---|---|---|---|---|
| **upstage/solar-mini-4-5, low** | **16, 17, 17** | **16** | **$0.0030** | 10.5 | **17** |
| openai/gpt-6-luna, low (baseline) | 19, 16, 18 | 16 | $0.0073 | 4.2 | 19 |
| deepseek/deepseek-v4-flash-0731, low | 17, 16, 16 | 16 | $0.0191 | 8.1 | |
| deepseek/deepseek-v4.1-flash-1017, low | 19, 18, 18 | 18 | $0.0205 | 6.5 | |
| qwen/qwen3.7-flash, low | 16, 16, 16 | 16 | $0.0224 | 56.5 | |

These failed the screen (one run each, stopped at 11 wrong):

| Model | Score |
|---|---|
| inclusionai/ling-3.0-flash | 14 / 25 |
| ibm-granite/granite-4.2-8b | 14 / 25 |
| openai/gpt-oss-120b | 11 of 22 |
| amazon/nova-micro-v1 | 7 of 18 |
| cohere/command-r7b-12-2024 | 4 of 15 |
| meta-llama/llama-3.1-8b-instruct | 1 of 12 |
| mistralai/mistral-nemo | 0 of 11 |
| google/gemma-3-12b-it | 0 of 11 |

## What I learned

1. **The list price is a poor guide to the real cost.** Luna lists at $0.028 a run but costs $0.007, because OpenRouter caches the system prompt it resends on every call. DeepSeek V4.1 Flash lists at $0.007 but costs $0.021, because of its reasoning tokens.
2. **One run isn't enough.** Luna scored anywhere from 16 to 19 across 3 runs of the same queue. Ling 3.0 Flash, which passed for other students, scored 14 here.
3. **The cheapest models fail by not using the tools.** Mistral Nemo and Gemma 3 12B mostly answered in plain text instead of calling `record_decision`, so no decision was recorded.
4. **Solar is cheap, but it makes the costly kind of mistake.** It got 44 of 45 routine claims right across its 3 runs, but only 6 of 15 hard ones, against Luna's 12. Its most frequent miss is approving a trip delay where the carrier's letter leaves out the cause, where the handler referred. A wrong approval pays out money the policy doesn't owe.
5. **The margin is thin.** Solar's worst run is 16, one above the target. For a production choice I would run it more often and weigh the kinds of mistakes as well as the count.

## Part 2: Solar on Varun Singh's lean agent

Varun Singh's lean agent (`community_contributions/varun_singh/`) changed the agent instead of the model, and left open which is the cheapest model that runs it. [`week1day2_solar_lean_agent.ipynb`](week1day2_solar_lean_agent.ipynb) runs his best version ("6 + fixes, short wording") on Solar and Luna, using his code unchanged. Each ran 3 times on each set.

| Agent | Model | Queue runs | Held-out runs | Cost a run (held-out) |
|---|---|---|---|---|
| Lab's agent | Solar | 16, 17, 17 | 17 | $0.0027 |
| Lab's agent | Luna | 19, 16, 18 | 19 | $0.0086 |
| **Lean agent** | **Solar** | **23, 25, 24** | **23, 24, 23** | **$0.0028** |
| Lean agent | Luna | 23, 24, 22 | 22, 22, 22 | $0.0047 |

- **The agent mattered more than the model.** On the lean agent, Solar's worst run rose from 16 to 23 at the same cost, level with Luna at about 40% less.
- **It fixed Solar's weak spots.** Solar's hard claims went from 2 to 5 of 5, and its wrong approvals on the queue from 15 to 0 over 3 runs.
- **It holds on unseen claims:** the worst run is 23 on both the queue and the held-out set.
- **My Luna numbers reproduce Varun's.**
- **The trade-off is speed:** a run took about 100 seconds against 15 for Luna, with 5 claims at a time.

## Running it

Both notebooks run from this folder on the course's `.venv` kernel. The lean notebook reads the lab agent's runs from `results/` for its comparison.

- **Paid.** Set `RUN_PAID = True` to call the models. In the sweep, `BUDGET` stops spending at $1. Each finished run is saved in `results/` or `results_lean/`.
- **Free.** With `RUN_PAID = False` (the default), a notebook only reads saved runs and makes no paid calls. My runs aren't in this PR, so a fresh copy needs one paid run first; the numbers above come from them.
- **Caveat.** The candidate list comes from OpenRouter's live prices, so a later run may screen different models.
