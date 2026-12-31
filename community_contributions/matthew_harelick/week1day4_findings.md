# Week 1 Day 4 lab: token cost, accuracy and speed of open models

## Intro

This exercise allows for research into the optimal model for a client's claim process.

Model and inference services are chosen by accuracy, cost, and speed. As the experiment is constructed, speed is just a measure of what feels good or reasonable. Speed or latency actually has a cost. Latency can decide whether the agent is faster than an adjuster. Latency impacts the bottom line in terms of user satisfaction, customer retention, and business reputation. If latency had a proposed cost then model and inference choices can be made on the basis of hard facts rather than guesses.

## What we did

I ran the lab's models on the 20 UnderCover claims, then changed the prompt to send fewer tokens and ran the models again.

- **Initial:** three full runs with the Limits table in the system prompt.
- **Shortened:** two full runs with the Limits table removed.

Each run saved a CSV of every claim ([results/week1day4/](https://github.com/mharelick/undercover/tree/matthew_harelick-week1day4/community_contributions/matthew_harelick/results/week1day4)). Every row records the decision, whether the decision was right, the input tokens, the cost and the seconds.

**Changes**

- **Shortened prompt:** the Limits table is out of the system prompt, and each claim's limits now come from `data/plans.json` in the claim's own user message.
- **Failure states in the spec:** `docs/SPEC.md` now records a failed claim as `fail` with a reason, counted as not right and never as `refer`.
- **Failed claims don't stop a run:** the notebook records a `fail` row for each failed claim and goes on to the next claim.
- **Separate result files:** each shortened run saves as `<timestamp>-shortened-summary.csv` and `<timestamp>-shortened-every-claim.csv`.
- **A proposed price on latency:** one cent for every second a run takes beyond the fastest run, so speed counts in the model choice.

## Finalized results

1. The shortened prompt cut input tokens per claim by 13 to 19 percent, and accuracy rose for seven of the eleven models.
2. Without a price on latency, the choice is DeepSeek v4.1 Flash with the shortened prompt: 16 of 20 right, about a cent a run.
3. At one cent a second, the choice is Qwen 3.8 27B (low) on Cerebras with the shortened prompt: 15 of 20 right, about 12 cents a run with waiting included, and 50 to 75 times faster than DeepSeek.
4. For data kept in house, the choice is Qwen 3.5 4b: no failed claims in five runs, and 6 to 10 of 20 right.

## Evidence

### Where the evidence lives

The results from the experiment are collected in a branch of this repo  linked to urls below:

- **Lab folder:** https://github.com/mharelick/undercover/tree/week1day4-lab/labs
- **Lab notebook:** https://github.com/mharelick/undercover/blob/week1day4-lab/labs/week1day4.ipynb
- **Spec change:** https://github.com/mharelick/undercover/blob/week1day4-lab/docs/SPEC.md

The links above point to the `week1day4-lab` branch on my fork. The branch isn't merged.
The lab files are kept separate from this PR so as not to directly change Ed Donner's class files.

#### Spec change: failure states

We updated `docs/SPEC.md` so that failure states are part of the experiment. A claim that fails (for example a timeout, or a reply that doesn't match the schema) is recorded with the status `fail` and a reason in the rationale. A failed claim counts as not right, and a failed claim is never recorded as `refer`, which means the model read the claim and a person should look at the claim. The spec change is on the `week1day4-lab` branch, not in this contribution. Local Ollama calls have a 120-second limit. Gemma 4 e4b and MiMo produced the most failures.

#### Notebook changes: the shortened prompt

- Take the Limits table out of the prompt. The table was in the policy wording, so every prompt carried the table. The same numbers are derivable from `data/plans.json` (per-plan limits, the deductible rule and the electronics add-on), so the notebook now looks the numbers up. Each claim's limits are built by `make_limits` and sent only in the claim's own user message. The table is no longer sent with every prompt.
- Record a `fail` row for each failed claim, so one bad claim does not stop the run.
- Save each run as `<timestamp>-shortened-summary.csv` and `<timestamp>-shortened-every-claim.csv`.

The notebook itself is not in this folder. The notebook lives on the `week1day4-lab` branch, and the notebook's diff against `main` is too large for this contribution (9 files, about 7,700 lines against a limit of 5 files and 2,000 lines).

### Result 1: the shortened prompt

**Result 1.** The shortened prompt cut input tokens per claim by 13 to 19 percent, and accuracy rose for seven of the eleven models.

#### Tokens

Input tokens per claim fell for every model, by 13 to 19 percent.

| Model | Baseline tokens | Shortened tokens |
|---|---|---|
| DeepSeek v4.1 Flash | 1,190 | 1,048 |
| Nemotron 3 Ultra | 1,211 | 982 |
| Qwen 3.8 27B (high) | 1,484 | 1,243 |
| Mistral Medium 3.5 | 1,212 | 984 |

These counts are exact. Each provider bills by these input tokens.

#### Accuracy

Claims right out of 20, averaged over the runs for each model.

| Model | Baseline | Shortened |
|---|---|---|
| DeepSeek v4.1 Flash | 15.0 | 16.0 |
| Nemotron 3 Ultra | 12.7 | 15.0 |
| Qwen 3.8 27B (low) | 14.0 | 15.0 |
| Kimi K3 | 13.3 | 14.5 |
| Qwen 3.8 27B (high) | 12.7 | 14.0 |
| Mistral Medium 3.5 | 10.3 | 12.0 |
| Gemma 4 e2b | 5.7 | 7.0 |
| MiMo | 11.3 | 11.0 |
| Qwen 3.5 4b | 8.7 | 7.5 |
| Qwen 3.8 27B (none) | 12.7 | 10.0 |
| GLM 5.3 Flash | 12.7 | 10.5 |

Seven models improved and MiMo held. Three dropped: Qwen 3.8 (none), GLM and Qwen 3.5 4b. With 20 claims, a change of one or two claims can be noise, so the drops need the third run before acting on the drops. Gemma 4 e4b is left out: Gemma 4 e4b failed on 5 of 20 claims in the first shortened run and was stopped in the second.

#### Cost and speed

Total cost across the billed models fell from about $0.45 per run to about $0.36 to $0.37. Cost per model moved between runs with the same prompt, so the total is a rough figure. The token count is the solid evidence.

Seconds per claim, on the shortened runs:

- DeepSeek v4.1 Flash: about 48 seconds, about $0.013 per run.
- Qwen 3.8 27B (low): about 0.7 seconds, about $0.05 per run.

#### All models, both prompts

Each row averages the runs for that model. "Baseline" is the prompt with the Limits table. "Shortened" is the prompt without the Limits table. Accuracy is claims right out of 20. Tokens are input tokens per claim, leaving out failed claims. Seconds are per claim, leaving out failed claims. Cost is per 20-claim run.

| Model | Accuracy: baseline → shortened | Tokens: baseline → shortened | Seconds: baseline → shortened | Cost per run: baseline → shortened |
|---|---|---|---|---|
| **DeepSeek v4.1 Flash** | **15.0 → 16.0** | 1,190 → 1,048 | 12.6 → 48.4 | $0.029 → $0.013 |
| Nemotron 3 Ultra | 12.7 → 15.0 | 1,211 → 982 | 5.1 → 53.6 | $0.041 → $0.041 |
| Qwen 3.8 27B (low) | 14.0 → 15.0 | 1,472 → 1,231 | 8.8 → 0.7 | $0.059 → $0.052 |
| Kimi K3 | 13.3 → 14.5 | 1,350 → 1,177 | 2.0 → 42.5 | $0.110 → $0.090 |
| Qwen 3.8 27B (high) | 12.7 → 14.0 | 1,484 → 1,243 | 2.5 → 1.2 | $0.105 → $0.080 |
| Mistral Medium 3.5 | 10.3 → 12.0 | 1,212 → 984 | **1.1** → 1.1 | $0.053 → $0.045 |
| MiMo | 11.3 → 11.0 | 1,177 → 947 | 16.5 → 15.3 | $0.015 → $0.013 |
| **GLM 5.3 Flash** | 12.7 → 10.5 | **1,089** → **910** | 1.4 → 1.6 | **$0.004** → **$0.004** |
| Qwen 3.8 27B (none) | 12.7 → 10.0 | 1,448 → 1,207 | 1.2 → **0.3** | $0.035 → $0.029 |
| Qwen 3.5 4b (local) | **8.7** → 7.5 | 1,207 → 966 | 14.0 → 8.9 | free |
| Gemma 4 e2b (local) | 5.7 → 7.0 | 1,203 → 969 | **5.8** → **2.9** | free |
| Gemma 4 e4b (local) | 8.0 → **10.0** | **1,198** → **962** | 12.9 → 3.9 | free |

Bold marks the best in each column for each prompt: highest accuracy, fewest tokens, fastest, and lowest cost among the paid models. The local models are free, so the local models are left out of the cost comparison. The local models' bold values are the best among the local models only.

Notes:

- Gemma 4 e4b has one shortened run, because Gemma 4 e4b was dropped from the second. The second run was taking an extremely long time, so the run was stopped, which invalidated the run. Gemma 4 e4b's shortened figures come from that one run, and that run had 5 failed claims. Gemma 4 e4b's 10.0 is the highest local score, but Gemma 4 e4b is not the most dependable local model.
- Seconds vary a lot between runs for the same model, because the hosted models' response times change. Treat the speed column as a rough guide. The seconds for DeepSeek and Kimi, for example, moved by a factor of 20 or more.
- Cost for DeepSeek varied between baseline runs, so DeepSeek's baseline cost is an average of three different figures.

### Result 2: the choice without a price on latency

**Result 2.** Without a price on latency, the choice is DeepSeek v4.1 Flash with the shortened prompt: 16 of 20 right, about a cent a run.

No single model is best on accuracy, cost and speed together, so the choice needs a price on latency. Neither the spec nor the course materials give a price on latency, so this write-up proposes a price and shows how the choice changes.

Each table has one row per model and prompt. "Normal" is the baseline prompt with the Limits table, and "shortened" is the prompt without the Limits table. Every figure is an average over that model's runs.

Only accuracy and the API bill count. Speed isn't priced, so whether a model is fast enough is left to judgement.

**Winners**

| Measure | Model and prompt | Claims right | API cost per run |
|---|---|---|---|
| **Most accurate** | **DeepSeek v4.1 Flash, shortened** | **16.0** | **$0.013** |
| Cheapest paid model | GLM 5.3 Flash, normal | 12.7 | $0.004 |
| Most accurate local model | Qwen 3.5 4b, normal | 8.7 | free |

**All models, sorted by claims right, then by cost**

| Model | Prompt | Claims right | API cost per run |
|---|---|---|---|
| **DeepSeek v4.1 Flash** | **shortened** | **16.0** | **$0.013** |
| DeepSeek v4.1 Flash | normal | 15.0 | $0.029 |
| Nemotron 3 Ultra | shortened | 15.0 | $0.041 |
| Qwen 3.8 27B (low) | shortened | 15.0 | $0.052 |
| Kimi K3 | shortened | 14.5 | $0.090 |
| Qwen 3.8 27B (low) | normal | 14.0 | $0.059 |
| Qwen 3.8 27B (high) | shortened | 14.0 | $0.080 |
| Kimi K3 | normal | 13.3 | $0.110 |
| GLM 5.3 Flash | normal | 12.7 | $0.004 |
| Qwen 3.8 27B (none) | normal | 12.7 | $0.035 |
| Nemotron 3 Ultra | normal | 12.7 | $0.041 |
| Qwen 3.8 27B (high) | normal | 12.7 | $0.104 |
| Mistral Medium 3.5 | shortened | 12.0 | $0.045 |
| MiMo | normal | 11.3 | $0.015 |
| MiMo | shortened | 11.0 | $0.013 |
| GLM 5.3 Flash | shortened | 10.5 | $0.004 |
| Mistral Medium 3.5 | normal | 10.3 | $0.052 |
| Gemma 4 e4b (local) | shortened | 10.0 | free |
| Qwen 3.8 27B (none) | shortened | 10.0 | $0.029 |
| Qwen 3.5 4b (local) | normal | 8.7 | free |
| Gemma 4 e4b (local) | normal | 8.0 | free |
| Qwen 3.5 4b (local) | shortened | 7.5 | free |
| Gemma 4 e2b (local) | shortened | 7.0 | free |
| Gemma 4 e2b (local) | normal | 5.7 | free |

![Accuracy against API cost](https://raw.githubusercontent.com/mharelick/undercover/refs/heads/matthew_harelick-week1day4/community_contributions/matthew_harelick/results/week1day4/accuracy_vs_cost.png)

**Choice: DeepSeek v4.1 Flash with the shortened prompt.** DeepSeek is the most accurate, at 16 of 20, and costs about a cent per run of 20 claims. DeepSeek is also among the slowest, at about 48 seconds a claim on the shortened prompt. Without a price on latency, whether 48 seconds a claim is acceptable is the kind of guess the intro warns about.

### Result 3: the choice with a price on latency

**Result 3.** At one cent a second, the choice is Qwen 3.8 27B (low) on Cerebras with the shortened prompt: 15 of 20 right, about 12 cents a run with waiting included, and 50 to 75 times faster than DeepSeek.

**The proposal.** To turn speed into a fact, latency needs a price. The fastest full run of 20 claims took 6.2 seconds (Qwen 3.8 27B, no reasoning, on Cerebras). Those 6.2 seconds are free. Every second a run takes beyond 6.2 seconds costs 1 cent. The total cost of a run is the run's API cost plus the latency cost. One cent a second is $36 an hour. One cent a second is a proposal, not a measured figure, and a client could replace one cent a second with the real cost of a handler's or a customer's time. The figure prices waiting time only. The figure leaves out the effects the intro names, such as customer satisfaction, retention and reputation, so the real cost of latency is likely higher.

**Arithmetic or geometric.** Run times varied a lot between runs of the same model, because the hosted providers were sometimes slow. One shortened run of Nemotron took 34 minutes, while the other took under two. The arithmetic mean counts that slow run in full. The geometric mean dampens the slow run. Both are shown, so a reader can see how much the choice depends on one bad run.

**Left out.** Gemma 4 e4b and MiMo are left out of these tables. A failed claim records 0 seconds, so models with failed claims would look faster than the models were.

**The rule for choosing.** The cheapest run overall, Qwen 3.8 27B (none) with the shortened prompt, got only 10 of 20 right. A cheap run that gets half the claims wrong isn't a good choice, so the choice is the lowest total cost among the runs with at least 14 of 20 right.

#### Arithmetic mean of run times

**Winners**

| Measure | Model and prompt | Claims right | Total cost per run |
|---|---|---|---|
| **Lowest cost with 14 or more right** | **Qwen 3.8 27B (low), shortened** | **15.0** | **$0.12** |
| Lowest cost overall | Qwen 3.8 27B (none), shortened | 10.0 | $0.04 |
| Most accurate | DeepSeek v4.1 Flash, shortened | 16.0 | $9.63 |

**All models, sorted by total cost**

| Model | Prompt | Claims right | API cost | Mean run time | Total cost per run |
|---|---|---|---|---|---|
| Qwen 3.8 27B (none) | shortened | 10.0 | $0.029 | 7 s | $0.04 |
| **Qwen 3.8 27B (low)** | **shortened** | **15.0** | **$0.052** | **13 s** | **$0.12** |
| Mistral Medium 3.5 | shortened | 12.0 | $0.045 | 23 s | $0.21 |
| GLM 5.3 Flash | normal | 12.7 | $0.004 | 27 s | $0.21 |
| Mistral Medium 3.5 | normal | 10.3 | $0.052 | 23 s | $0.22 |
| Qwen 3.8 27B (none) | normal | 12.7 | $0.035 | 24 s | $0.22 |
| Qwen 3.8 27B (high) | shortened | 14.0 | $0.080 | 24 s | $0.26 |
| GLM 5.3 Flash | shortened | 10.5 | $0.004 | 33 s | $0.27 |
| Kimi K3 | normal | 13.3 | $0.110 | 40 s | $0.45 |
| Gemma 4 e2b (local) | shortened | 7.0 | free | 59 s | $0.53 |
| Qwen 3.8 27B (high) | normal | 12.7 | $0.104 | 50 s | $0.54 |
| Nemotron 3 Ultra | normal | 12.7 | $0.041 | 101 s | $0.99 |
| Gemma 4 e2b (local) | normal | 5.7 | free | 116 s | $1.10 |
| Qwen 3.5 4b (local) | shortened | 7.5 | free | 177 s | $1.71 |
| Qwen 3.8 27B (low) | normal | 14.0 | $0.059 | 175 s | $1.75 |
| DeepSeek v4.1 Flash | normal | 15.0 | $0.029 | 252 s | $2.49 |
| Qwen 3.5 4b (local) | normal | 8.7 | free | 280 s | $2.74 |
| Kimi K3 | shortened | 14.5 | $0.090 | 849 s | $8.52 |
| DeepSeek v4.1 Flash | shortened | 16.0 | $0.013 | 967 s | $9.63 |
| Nemotron 3 Ultra | shortened | 15.0 | $0.041 | 1,071 s | $10.69 |

![Accuracy against total cost, arithmetic mean](https://raw.githubusercontent.com/mharelick/undercover/refs/heads/matthew_harelick-week1day4/community_contributions/matthew_harelick/results/week1day4/accuracy_vs_total_cost_arithmetic.png)

#### Geometric mean of run times

**Winners**

| Measure | Model and prompt | Claims right | Total cost per run |
|---|---|---|---|
| **Lowest cost with 14 or more right** | **Qwen 3.8 27B (low), shortened** | **15.0** | **$0.12** |
| Lowest cost overall | Qwen 3.8 27B (none), shortened | 10.0 | $0.03 |
| Most accurate | DeepSeek v4.1 Flash, shortened | 16.0 | $6.75 |

**All models, sorted by total cost**

| Model | Prompt | Claims right | API cost | Mean run time | Total cost per run |
|---|---|---|---|---|---|
| Qwen 3.8 27B (none) | shortened | 10.0 | $0.029 | 7 s | $0.03 |
| **Qwen 3.8 27B (low)** | **shortened** | **15.0** | **$0.052** | **13 s** | **$0.12** |
| Qwen 3.8 27B (none) | normal | 12.7 | $0.035 | 19 s | $0.16 |
| Mistral Medium 3.5 | shortened | 12.0 | $0.045 | 23 s | $0.21 |
| GLM 5.3 Flash | normal | 12.7 | $0.004 | 27 s | $0.21 |
| Mistral Medium 3.5 | normal | 10.3 | $0.052 | 23 s | $0.22 |
| Qwen 3.8 27B (high) | shortened | 14.0 | $0.080 | 24 s | $0.26 |
| GLM 5.3 Flash | shortened | 10.5 | $0.004 | 32 s | $0.26 |
| Kimi K3 | normal | 13.3 | $0.110 | 40 s | $0.45 |
| Gemma 4 e2b (local) | shortened | 7.0 | free | 56 s | $0.50 |
| Qwen 3.8 27B (high) | normal | 12.7 | $0.104 | 46 s | $0.50 |
| Gemma 4 e2b (local) | normal | 5.7 | free | 103 s | $0.97 |
| Nemotron 3 Ultra | normal | 12.7 | $0.041 | 100 s | $0.98 |
| Qwen 3.8 27B (low) | normal | 14.0 | $0.059 | 110 s | $1.10 |
| Qwen 3.5 4b (local) | shortened | 7.5 | free | 177 s | $1.71 |
| DeepSeek v4.1 Flash | normal | 15.0 | $0.029 | 204 s | $2.00 |
| Kimi K3 | shortened | 14.5 | $0.090 | 226 s | $2.28 |
| Qwen 3.5 4b (local) | normal | 8.7 | free | 246 s | $2.40 |
| Nemotron 3 Ultra | shortened | 15.0 | $0.041 | 441 s | $4.38 |
| DeepSeek v4.1 Flash | shortened | 16.0 | $0.013 | 680 s | $6.75 |

![Accuracy against total cost, geometric mean](https://raw.githubusercontent.com/mharelick/undercover/refs/heads/matthew_harelick-week1day4/community_contributions/matthew_harelick/results/week1day4/accuracy_vs_total_cost_geometric.png)

#### The choice with a cost for latency

**Choice: Qwen 3.8 27B (low) on Cerebras, with the shortened prompt.** Qwen 3.8 27B (low) gets 15 of 20 right, one fewer than DeepSeek, for about 12 cents a run, against $6.75 to $9.63 for DeepSeek. The choice is the same with either mean, so the choice doesn't depend on the one slow run.

With a price on time, the local models lose their advantage. The local models cost nothing per call, but are slow on a laptop and score lower.

#### What pricing latency changes

Without a price on latency, DeepSeek v4.1 Flash looks best on accuracy, and DeepSeek's slowness is a matter of opinion. At one cent a second, Qwen 3.8 27B (low) on Cerebras wins: Qwen 3.8 27B (low) gets one fewer claim right and is 50 to 75 times faster. The choice now rests on a single figure, the cost of a second of waiting, which a client can measure and replace. A client who wants a model chosen on hard facts needs to supply that figure.

### Result 4: keeping data in house (local models)

**Result 4.** For data kept in house, the choice is Qwen 3.5 4b: no failed claims in five runs, and 6 to 10 of 20 right.

A client may require that claim and other client confidential data stay local to the client's own network. In that case the data cannot be sent out to OpenRouter or Cerebras. For such clients, the lab's Ollama models run locally, with no API calls and no cost per claim. Results for the three local models (claims right out of 20, failures counted as not right):

| Model | Baseline runs | Shortened runs | Failures | Seconds per claim |
|---|---|---|---|---|
| Qwen 3.5 4b | 7, 10, 9 | 9, 6 | 0 in all runs | 9 in most runs (25 in the first) |
| Gemma 4 e4b | 6, 9, 9 | 10 (one run) | 1 to 5 per run | 4 to 24 |
| Gemma 4 e2b | 6, 6, 5 | 8, 6 | 0 in all runs | 2 to 9 |

**Best local result: Qwen 3.5 4b.** Qwen 3.5 4b never failed a claim in any of the five runs, and Qwen 3.5 4b scored 6 to 10 right out of 20. Qwen 3.5 4b is slower than Gemma e2b, at about nine seconds per claim, but Qwen 3.5 4b is the most dependable on this set.

Gemma 4 e4b scored as high as 10, but Gemma 4 e4b failed between one and five claims per run and was slow enough that Gemma 4 e4b was dropped from the second shortened run. Gemma 4 e2b is the fastest, but Gemma 4 e2b scores lowest.

Local runs cost nothing per claim, but local run times depend on the computer. The seconds above will change with hardware.
