# Week 1 Day 2 challenge: the cheapest model that runs the agent at 15 / 25, consistently

`week1day2_cheapest_agent.ipynb` runs the lab's agent, with the same instructions, tools and scoring, on nine cheap models from OpenRouter that support tool calling. One run of 25 claims can move by three or four claims, so a single good run proves little. Every model has to clear the same bar:

1. **Screen:** one run each. Under 12 and a model stops there.
2. **Repeat:** two more runs for the rest.
3. **Pass:** at least 15 in all three runs. The cheapest model that passes wins.

## Result

| Model | Lowest | Average | Highest | Cost for the queue | Passes |
|---|---|---|---|---|---|
| **upstage/solar-mini-4-5** | **15** | 16.0 | 17 | **$0.0029** | yes |
| openai/gpt-6-luna, the lab's model | 16 | 17.0 | 18 | $0.0070 | yes |
| qwen/qwen3.7-flash | 15 | 15.7 | 16 | $0.0154 | yes |
| deepseek/deepseek-v4.1-flash-1017 | 17 | 18.3 | 19 | $0.0181 | yes |
| google/gemma-4-26b-a4b-it | 15 | 17.3 | 19 | $0.0296 | yes |
| inclusionai/ling-3.0-flash | 14 | 15.0 | 16 | $0.0065 | no |
| openai/gpt-oss-20b | 10 | | | $0.0050 | screened out |
| mistralai/mistral-nemo | 3 | | | $0.0031 | screened out |
| meta-llama/llama-3.1-8b-instruct | 2 | | | $0.0070 | screened out |

**Solar Mini 4.5 is the cheapest model that passes, at 2.4 times cheaper than Luna,** but only just: its worst run was exactly 15. For a margin, DeepSeek v4.1 Flash never dropped below 17 and was the fastest of the models that passed, at 6 seconds a claim, for about six times Solar's cost.

## What I learned

- **The price per token isn't the price.** Qwen and DeepSeek cost less per token than Luna, yet two or three times more for the queue, because they use far more tokens to reason.
- **Some small models can't run the agent at all.** Mistral Nemo and Llama 3.1 8B often never called `record_decision`, so the claim had no decision. An agent needs a model that follows the tool loop as well as one that decides well.
- **No model got a `manual` claim right, in any run.** Those need the claims manual, which the agent never sees. That's a limit of what the agent knows, and no model choice changes it.

A full run takes about 45 minutes and costs about 25 cents.
