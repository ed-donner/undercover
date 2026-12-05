# Experiment 3: choosing a model for the UnderCover agent

Five models decided the 25 claims in the `harder-claims` dataset three times each, once as the baseline agent, which works out each payout itself, and once with the payout tool. That makes 30 runs and 750 decisions, each scored against the handler's. The runs took place on 28 November 2026, through OpenRouter, and cost about $2.70 in all.

The files beside this one:

| File | What it holds |
|---|---|
| `week2day1_model_choice.ipynb` | The Week 2 Day 1 lab with an Experiment 3 section: pick models, reasoning efforts and the number of runs in a small form, run the claims on each, and compare them in a table and two charts |
| `week2day1_model_choice_results.csv` | Each choice's scores, averaged over its three runs |
| `week2day1_model_choice_chart.html` | Each model's average accuracy against cost, with bars for the spread across runs and a dotted line from baseline to payout tool. It loads Plotly from the web, so it needs an internet connection to display |

## The short answer

- **Use the payout tool.** It made four of the five models more accurate, and cut the cost of their mistakes by 60% to 90%, for 10% to 30% more in LLM cost.
- **For the fewest costly mistakes, use GPT-6 Sol with the payout tool.** It got 24 of 25 right in every run. Its only mistakes were referring claims to a handler, which is the safe way to be wrong: it never paid the wrong amount and never declined a good claim.
- **For accuracy at a low price, use DeepSeek V4.1 Flash or MiMo V2.6 Pro with the payout tool.** Both averaged 97.3%. DeepSeek costs half as much, but its one repeated mistake underpaid a customer by $420. MiMo's mistakes were smaller.
- **For the lowest cost, use GPT-6 Luna with the payout tool.** At 93.3% it's a little behind, but it costs about a quarter of DeepSeek and a twelfth of Sol.
- **Don't use Gemini 3.5 Flash Lite** for this work. It was the least accurate with and without the tool, and its mistakes were the most expensive.

## The models

Prices are OpenRouter's, per million tokens, input and output.

| Model | Reasoning effort | Price |
|---|---|---|
| GPT-6 Luna (`openai/gpt-6-luna`) | medium | $0.10 / $0.50 |
| GPT-6 Sol (`openai/gpt-6-sol`) | low | $2.00 / $10.00 |
| DeepSeek V4.1 Flash (`deepseek/deepseek-v4.1-flash`) | medium | $0.05 / $0.57 |
| MiMo V2.6 Pro (`xiaomi/mimo-v2.6-pro`) | medium | $0.44 / $0.87 |
| Gemini 3.5 Flash Lite (`google/gemini-3.5-flash-lite`) | low | $0.30 / $2.50 |

## Results

**Accuracy** means the decision matches the handler's and the payout is within a dollar. **Decision accuracy** counts the decision alone. **Cost of mistakes** is what the wrong answers would cost UnderCover in a run of 25 claims: the payout difference when the decision is right, the payout when the agent approves a claim the handler didn't, $1,500 for a wrongful decline and $50 for a needless referral.

### With the payout tool

| Model | Accuracy | Right per run (lowest to highest) | Decision accuracy | Right in all 3 runs | LLM cost per run | Cost of mistakes per run |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 97.3% | 24–25 | 100% | 24 of 25 claims | $0.055 | $280 |
| MiMo V2.6 Pro | 97.3% | 24–25 | 98.7% | 23 | $0.114 | $100 |
| GPT-6 Sol | 96.0% | 24–24 | 96.0% | 23 | $0.183 | $50 |
| GPT-6 Luna | 93.3% | 23–24 | 97.3% | 21 | $0.016 | $133 |
| Gemini 3.5 Flash Lite | 69.3% | 17–18 | 92.0% | 15 | $0.108 | $5,849 |

### The baseline

| Model | Accuracy | Right per run (lowest to highest) | Decision accuracy | Right in all 3 runs | LLM cost per run | Cost of mistakes per run |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 94.7% | 22–25 | 98.7% | 21 of 25 claims | $0.049 | $1,106 |
| GPT-6 Sol | 93.3% | 23–24 | 96.0% | 22 | $0.142 | $140 |
| MiMo V2.6 Pro | 89.3% | 22–23 | 94.7% | 19 | $0.100 | $272 |
| GPT-6 Luna | 82.7% | 19–22 | 93.3% | 18 | $0.014 | $1,454 |
| Gemini 3.5 Flash Lite | 73.3% | 18–19 | 89.3% | 16 | $0.132 | $9,065 |

### What the payout tool changed

| Model | Accuracy | Cost of mistakes per run | LLM cost per run |
|---|---|---|---|
| GPT-6 Luna | 82.7% → 93.3% | $1,454 → $133 | +12% |
| MiMo V2.6 Pro | 89.3% → 97.3% | $272 → $100 | +14% |
| DeepSeek V4.1 Flash | 94.7% → 97.3% | $1,106 → $280 | +11% |
| GPT-6 Sol | 93.3% → 96.0% | $140 → $50 | +29% |
| Gemini 3.5 Flash Lite | 73.3% → 69.3% | $9,065 → $5,849 | −18% |

The tool helped most where the model's own arithmetic was weakest. Luna's baseline overpaid eight times across its three runs, and with the tool it overpaid twice. Every model's runs also became more consistent: the gap between a model's best and worst run shrank or stayed the same.

## Cost: tokens are cheap, mistakes are not

| Model, with the payout tool | LLM cost per 1,000 claims | Cost of mistakes per claim | Total per claim |
|---|---|---|---|
| GPT-6 Sol | $7.31 | $2.00 | $2.01 |
| MiMo V2.6 Pro | $4.54 | $4.00 | $4.00 |
| GPT-6 Luna | $0.63 | $5.34 | $5.34 |
| DeepSeek V4.1 Flash | $2.18 | $11.20 | $11.20 |
| Gemini 3.5 Flash Lite | $4.33 | $233.94 | $233.94 |

Even the most expensive model costs less than a cent a claim, while one wrong payout can cost hundreds of dollars. So the choice should rest on accuracy and the kind of mistakes a model makes, not on its token price. By total cost, Sol is the cheapest choice despite the highest token price.

The price per token doesn't predict the cost per claim either. DeepSeek's input tokens cost half as much as Luna's, but it costs three to four times as much per run because it uses more of them. Gemini Flash Lite has a lowish input price, but costs about as much per run as MiMo because of its higher output price.

## The kinds of mistakes

Some mistakes cost far more than others, so it matters how a model goes wrong, not just how often.

| Model, with the payout tool | Mistakes in 75 decisions | What they were |
|---|---|---|
| GPT-6 Sol | 3 | All referrals: twice on CLM-1203, once on CLM-1213. A handler would catch these. |
| MiMo V2.6 Pro | 2 | One overpayment of $250 (CLM-1217) and one referral (CLM-1213) |
| DeepSeek V4.1 Flash | 2 | The same underpayment twice: CLM-1215 paid $995.93 against the handler's $1,415.78 |
| GPT-6 Luna | 5 | Two referrals, two overpayments of $79 (CLM-1215) and one underpayment of $142 (CLM-1218) |
| Gemini 3.5 Flash Lite | 23 | Declined a good claim in all three runs (CLM-1209), approved CLM-1213 for $2,868 in all three when the handler declined it, and overpaid often |

Referrals are the safest mistake: the claim goes to a handler, who decides it. Underpayments are the most worrying for the customer, because nobody may notice.

## The hardest claims

- **CLM-1213** was the most missed claim: 17 misses in 30 runs. The handler declined it. Most strong models referred it, which is the cautious answer. But Gemini approved it for about $2,868 in all six of its runs, as did DeepSeek's and Luna's baselines once each.
- **CLM-1215** came next with 16 misses. The handler paid $1,415.78, and most wrong answers were $1,494.78 or $1,500, about $79 too much. The models seem to apply a deduction or limit differently from the handler. The handler's rationale for this claim is worth reading.
- **CLM-1216, CLM-1202 and CLM-1203** were the next most missed, mostly by the weaker models and mostly on the payout amount.

These claims would be good test cases for future changes to the agent's instructions.

## Caveats

- **The sample is small.** With 25 claims, one claim is 4 percentage points of accuracy. With three runs, a difference of one claim between two models may be chance. The error bars in `week2day1_model_choice_chart.html` show how much each model varied.
- **The cost of mistakes rests on very few events.** DeepSeek's $280 a run with the payout tool comes from a single claim it got wrong twice. Another three runs could rank the top four differently.
- **The reasoning efforts aren't the same.** Sol and Gemini ran at low and the others at medium. Sol at medium might be more accurate, and would cost more.
- **The claims aren't a typical mix.** `harder-claims` is, as its name says, a hard set: 14 approvals, 5 declines and 6 referrals. Results on everyday claims would likely be better for every model.
- **Prices and models change.** These are OpenRouter's prices and models as of November 2026, and a model's behaviour can change when its provider updates it.

## Choosing a model

1. **If wrong payouts are what matter most,** choose GPT-6 Sol with the payout tool. It costs the most per claim in tokens, but its mistakes are the cheapest and safest.
2. **If you want high accuracy at low cost,** choose MiMo V2.6 Pro or DeepSeek V4.1 Flash with the payout tool. Rerun CLM-1215 on DeepSeek to see whether its underpayment is a pattern.
3. **If you're processing large volumes and every cent counts,** choose GPT-6 Luna with the payout tool, and expect a handler to review more of its decisions.
4. **Before deciding, rerun the top three with more runs,** and try Sol at medium effort. That would show whether the small gaps between them hold up.
