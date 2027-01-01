# Week 1 Day 2: cheapest agent that clears 15 / 25

This folder holds the assignment experiment in `week1day2_cheapest_agent.ipynb`. The lab agent is unchanged: `get_policy`, `record_decision`, and the same instructions and policy wording. Only the model changes, plus Luna's reasoning effort. Each candidate ran the 25-claim queue twice. A claim is right when the decision matches the handler and the payout is within $1. A model counts only if both runs score at least 15.

## Results

| Model | Effort | Run | Accuracy | Cost | Seconds |
|---|---|---|---|---|---|
| `openai/gpt-6-luna` | low | 1 | 17 / 25 | $0.007930 | 107.7 |
| `openai/gpt-6-luna` | low | 2 | 18 / 25 | $0.006771 | 102.1 |
| `openai/gpt-6-luna` | none | 1 | 13 / 25 | $0.007577 | 72.3 |
| `openai/gpt-6-luna` | none | 2 | 13 / 25 | $0.005389 | 80.2 |
| `google/gemini-2.5-flash-lite` | default | 1 | 10 / 25 | $0.016329 | 76.8 |
| `google/gemini-2.5-flash-lite` | default | 2 | 11 / 25 | $0.014988 | 72.9 |
| `deepseek/deepseek-v4.1-flash-1017` | default | 1 | 20 / 25 | $0.019896 | 151.1 |
| `deepseek/deepseek-v4.1-flash-1017` | default | 2 | 17 / 25 | $0.013449 | 137.6 |
| `openai/gpt-oss-20b` | default | 1 | 14 / 25 | $0.012185 | 153.1 |
| `openai/gpt-oss-20b` | default | 2 | 14 / 25 | $0.017447 | 211.9 |
| `qwen/qwen4-35b-a3b` | default | 1 | 16 / 25 | $0.011854 | 200.0 |
| `qwen/qwen4-35b-a3b` | default | 2 | 17 / 25 | $0.012199 | 234.9 |

Models that cleared 15 / 25 on both runs, cheapest first:

| Model | Effort | Min right | Max right | Total cost | Mean seconds |
|---|---|---|---|---|---|
| `openai/gpt-6-luna` | low | 17 | 18 | $0.014701 | 104.90 |
| `qwen/qwen4-35b-a3b` | default | 16 | 17 | $0.024053 | 217.45 |
| `deepseek/deepseek-v4.1-flash-1017` | default | 17 | 20 | $0.033345 | 144.35 |

## Results by difficulty

| Model | Effort | Run | Routine | Hard | Manual |
|---|---|---|---|---|---|
| `openai/gpt-6-luna` | low | 1 | 13 | 4 | 0 |
| `openai/gpt-6-luna` | low | 2 | 14 | 4 | 0 |
| `openai/gpt-6-luna` | none | 1 | 11 | 1 | 1 |
| `openai/gpt-6-luna` | none | 2 | 12 | 0 | 1 |
| `google/gemini-2.5-flash-lite` | default | 1 | 10 | 0 | 0 |
| `google/gemini-2.5-flash-lite` | default | 2 | 11 | 0 | 0 |
| `deepseek/deepseek-v4.1-flash-1017` | default | 1 | 15 | 5 | 0 |
| `deepseek/deepseek-v4.1-flash-1017` | default | 2 | 15 | 2 | 0 |
| `openai/gpt-oss-20b` | default | 1 | 14 | 0 | 0 |
| `openai/gpt-oss-20b` | default | 2 | 13 | 1 | 0 |
| `qwen/qwen4-35b-a3b` | default | 1 | 14 | 2 | 0 |
| `qwen/qwen4-35b-a3b` | default | 2 | 15 | 2 | 0 |

The lab notes that the policy wording is enough for the routine and hard claims, and that the manual claims need the claims manual. Almost every run scored 0 on the manual claims. Luna at `none` got 1 manual claim right on each run, and still missed the pass mark because it dropped the hard claims.

## Conclusion

The cheapest consistent model is **GPT-6 Luna at `low`**, at $0.0147 for two runs.

Qwen and DeepSeek also cleared 15 / 25 twice. DeepSeek had the highest scores, 20 and 17, but cost more than twice as much as Luna. Qwen was slower than both.

Luna at `none` was faster and slightly cheaper than Luna at `low`, but it scored 13 / 25 on both runs. The drop was mainly on the hard claims: 4 right with `low`, and 1 then 0 with `none`. Reasoning at `low` is what gets Luna over the pass mark.

DeepSeek's extra accuracy came from the routine and hard claims. On run 1 it got 15 routine and 5 hard. Gemini 2.5 Flash Lite and GPT-OSS 20B mostly got routine claims and almost none of the hard ones, which is why they stayed below 15. A lower list price did not mean a cheaper or better queue run, and both of those models cost more than Luna on these agent runs.

## One-claim check

On CLM-1001, Luna at `low` called `get_policy` for POL-2001, then `record_decision` with approve and a $420 payout.

## How to run

Open the notebook on the `.venv` kernel and run the cells in order. New OpenRouter accounts are limited to 20 requests a minute per model, so the notebook waits 10 seconds after each claim.
