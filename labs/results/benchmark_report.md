# Which cheap model can decide insurance claims?

December 27, 2026

## Findings

**Claude Haiku 5.5 is the cheapest model that qualifies**, at $0.0844 for 25 claims. It averaged 16.4/25 and reached 15 in 5 of 5 runs.

- **Cheapest overall:** Qwen4 35B, at $0.0098 a run, averaging 15.0/25.
- **Highest accuracy:** Claude Haiku 5.5, averaging 16.4/25 (65.6%).
- **Best value:** Claude Haiku 5.5, with the lowest cost per correct decision among the qualifying models ($0.00515).
- **Missed the target:** GPT-4.1 nano, GPT-4.1 mini, Gemini 3.5 Flash-Lite, Gemini 2.5 Flash-Lite, Qwen3.7 Flash, Qwen4 35B.
- **Reached 15 in some runs but didn't qualify:** Gemini 3.5 Flash-Lite, Qwen3.7 Flash, Qwen4 35B.
- **Consistency:** Claude Haiku 5.5 scored between 16 and 17, so its worst run was on or above the target. The widest spread was Qwen4 35B's, from 13 to 18.
- **Failed API calls:** 0 of 875 agent claims, all counted as wrong.

Five runs of the same 25 claims show how repeatable a model is on this queue, not how it would do on new claims.

## Leaderboard

| Model | Average Score | Accuracy | Average Cost | Average Time | Successful Runs | Lowest to Highest | Qualifies |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 16.4 | 65.6% | $0.0844 | 8.0s a claim | 5 of 5 | 16 to 17 | Yes |
| Qwen4 35B | 15.0 | 60.0% | $0.0098 | 4.3s a claim | 3 of 5 | 13 to 18 | No |
| Qwen3.7 Flash | 14.8 | 59.2% | $0.0185 | 45.4s a claim | 4 of 5 | 14 to 15 | No |
| GPT-4.1 nano | 7.4 | 29.6% | $0.0218 | 6.7s a claim | 0 of 5 | 7 to 8 | No |
| GPT-4.1 mini | 5.0 | 20.0% | $0.0514 | 6.4s a claim | 0 of 5 | 3 to 7 | No |
| Gemini 2.5 Flash-Lite | 11.6 | 46.4% | $0.0972 | 25.5s a claim | 0 of 5 | 11 to 12 | No |
| Gemini 3.5 Flash-Lite | 15.4 | 61.6% | $0.1814 | 4.8s a claim | 3 of 5 | 14 to 17 | No |

## Direct LLM baseline

One call per claim with no tools, run once. It doesn't count towards the target.

| Model | Correct | Accuracy % | Cost $ | Seconds a claim | Input tokens | Output tokens | Failed calls |
|---|---|---|---|---|---|---|---|
| GPT-4.1 nano | 5 | 20.0 | 0.00531 | 1.2 | 68523 | 2542 | 0 |
| GPT-4.1 mini | 11 | 44.0 | 0.02984 | 2.0 | 68523 | 3151 | 0 |
| Gemini 3.5 Flash-Lite | 13 | 52.0 | 0.03541 | 1.2 | 72195 | 5502 | 0 |
| Gemini 2.5 Flash-Lite | 13 | 52.0 | 0.02487 | 6.1 | 72195 | 52653 | 0 |
| Claude Haiku 5.5 | 18 | 72.0 | 0.01639 | 3.0 | 107881 | 11202 | 0 |
| Qwen3.7 Flash | 15 | 60.0 | 0.01136 | 31.4 | 76597 | 70741 | 0 |
| Qwen4 35B | 19 | 76.0 | 0.00554 | 2.1 | 72898 | 13135 | 0 |

## Method

- Every model worked the same 25 claims 5 times through a LangChain agent, with the same instructions and five tools.
- A claim is right when the decision matches the claims handler's and the payout is within $1.
- To qualify, a model must average at least 15/25 and reach 15 in at least 4 of 5 runs.
- Costs and tokens are the amounts OpenRouter reported. Times were measured with several claims running at once, and can include short waits when a call was retried.
- Temperature was 0 where supported, and reasoning effort was low for models that reason.
- The agent has a payout calculator, which the original lab's agent doesn't, so the two labs' scores aren't directly comparable.

## Models and prices

| Model | Id | Input $ per 1M tokens | Output $ per 1M tokens | Retires on |
|---|---|---|---|---|
| GPT-4.1 nano | openai/gpt-4.1-nano | 0.1 | 0.4 |  |
| GPT-4.1 mini | openai/gpt-4.1-mini | 0.4 | 1.6 | 2027-01-14 |
| Gemini 3.5 Flash-Lite | google/gemini-3.5-flash-lite | 0.3 | 2.5 |  |
| Gemini 2.5 Flash-Lite | google/gemini-2.5-flash-lite | 0.1 | 0.4 |  |
| Claude Haiku 5.5 | anthropic/claude-haiku-5.5 | 0.1 | 0.5 |  |
| Qwen3.7 Flash | qwen/qwen3.7-flash | 0.03 | 0.13 |  |
| Qwen4 35B | qwen/qwen4-35b-a3b | 0.06 | 0.36 |  |

Every claim's result is in `model_benchmark_results.csv`, and the charts are in `benchmark_charts/`.
