# Week 1 Day 4: a prompt 41% shorter, one claim behind

> **Short version:** The shortest prompt, `terse_text`, cut input tokens by 41% and stayed within one claim of the lab's short prompt over 40 labelled claims: **58/80 against 59/80**, with the same decision accuracy (**66/80**). On DeepSeek it got exactly the same claims right (32/40). The safer cut is `terse_json` at **29% fewer input tokens**: it tied the lab's prompt at 59/80. The prompt is not where the accuracy is lost: every short prompt misses the same claims that need the text inside a document.

The lab ends with this challenge:

> Try finding new ways to shorten the prompt that preserves the accuracy. Try finding a new way to get high accuracy results with as few tokens as possible.

The lab's stretch challenges (the product on local Ollama models, and RunPod with a vLLM server) are out of scope here. This is only about prompt compression on OpenRouter.

## Setup

I ran three short prompts on **40 labelled claims**: the 20 in the queue after dropping the manual claims, plus the 20 non-manual held-out claims. That is twice the lab's sample, so one claim is 2.5 points rather than 5.

The models are the two accuracy leaders from the lab's OpenRouter table: `deepseek/deepseek-v4.1-flash` at low effort and `nvidia/nemotron-3-ultra-550b-a55b` at medium. Both use DeepInfra. Temperature is 0 and the seed is fixed. One run per prompt, 240 calls, 0 errors, about $0.17 and 15 minutes of model time.

Scoring is the lab's: the decision must match the handler's and the payout must be within $1. The decision-only score is shown separately.

## The prompt ladder

| Prompt | Input tokens a claim | % of `lab_short` | What changed |
|---|---|---|---|
| `day2` | 2,619 (estimate) | 244% | Full policy wording; full claim with document text |
| `lab_short` | 1,168 | 100% | Lab's short sections; full limits table; compact JSON; no document text |
| `terse_json` | 834 | 71% | Terse rules; only the limit rows the claim needs; compact JSON |
| `terse_text` | 684 | 59% | Same terse rules; limit rows; plain-text claim without ids or summary |

The token counts for the three run prompts are actual `prompt_tokens` averages over the 40 claims. `day2` was not run, so its count is an estimate with the `o200k_base` tokenizer. `terse_text` sends about 26% of the Day 2 prompt's tokens and 59% of the lab's short prompt.

`day2` includes the text of every document, which all three short prompts leave out, so it is not a like-for-like baseline.

## Results

All three short prompts, both models together:

| Prompt | Right (decision + payout) | Decision right | Input tokens a claim | Cost for 80 claims |
|---|---|---|---|---|
| `lab_short` | **59/80 (73.8%)** | **66/80 (82.5%)** | 1,168 | $0.0611 |
| `terse_json` | **59/80 (73.8%)** | 65/80 (81.3%) | 834 | $0.0544 |
| `terse_text` | 58/80 (72.5%) | **66/80 (82.5%)** | 684 | $0.0560 |

The same rows, split by model:

| Model | Prompt | Right | Decision right | Input tokens | Cost a pass (40) | Sec a claim |
|---|---|---|---|---|---|---|
| DeepSeek | `lab_short` | 32/40 | 34/40 | 1,120 | $0.0158 | 5.0 |
| DeepSeek | `terse_json` | 31/40 | 33/40 | 810 | $0.0166 | 5.9 |
| DeepSeek | `terse_text` | **32/40** | **34/40** | 661 | $0.0196 | 6.8 |
| Nemotron | `lab_short` | 27/40 | 32/40 | 1,216 | $0.0453 | 1.4 |
| Nemotron | `terse_json` | **28/40** | 32/40 | 858 | $0.0378 | 1.4 |
| Nemotron | `terse_text` | 26/40 | 32/40 | 707 | $0.0364 | 1.4 |

The two models disagree about which terse prompt is best. On DeepSeek the 41% cut changes nothing; on Nemotron it loses one claim. The aggregate is the safer read: `terse_json` ties the baseline, and `terse_text` is one claim behind.

The queue and held-out split moves more than the aggregate on Nemotron: `terse_text` gets 11/20 on the queue and 15/20 on the held-out claims, against 14/20 and 13/20 for `lab_short`. That swing is a reason to read the combined score rather than one source on its own.

## What actually moves

On DeepSeek, `lab_short` and `terse_text` get exactly the same eight claims wrong. The one difference is `terse_json` on **CLM-1101**: it referred the claim because it decided the rebooking fee had no receipt, although the story says every receipt is attached. That is one false referral, not a missing rule.

On Nemotron there are five claims where `lab_short` and `terse_text` disagree:

| Claim | `lab_short` | `terse_text` | What happened |
|---|---|---|---|
| CLM-1008 | approve $2,240 | approve $2,440 | Forgot the $200 airline credit |
| CLM-1013 | decline | approve $64 | Read the 6-hour waiting period instead of 12 for Economy |
| CLM-1021 | approve $825 | approve $1,053 | Did not cap the headphones and console at the $300 per-item limit |
| CLM-1112 | approve $650 | approve $680 | Correctly applied Electronics Plus to the phone |
| CLM-1124 | refer | decline | Applied the vermin exclusion correctly |

Three losses and two gains, for a net of one claim. `terse_json` on Nemotron gains CLM-1014, CLM-1112 and CLM-1124, and loses CLM-1002 and CLM-1021: also a net of one, in the other direction.

The CLM-1013 mistake is the one that looks like a compression-specific risk. The prompt packs three values into one line, `wait 12/6/3 hours`, and the model picked the middle value for an Economy policy. Writing the active plan's value (`wait 12 hours`) would remove that ambiguity and still be shorter than the table.

## The errors that do not move

Six decision misses are identical across all three prompts on DeepSeek:

| Claim | Model said | Handler said | Where the missing fact is |
|---|---|---|---|
| CLM-1016 | approve $6,100 | decline | The May 14 urologist visit and CT scan in the discharge summary |
| CLM-1023 | approve $61 | refer | The carrier certificate gives the delay but not its cause |
| CLM-1025 | approve $71 | refer | The carrier certificate gives the delay but not its cause |
| CLM-1108 | approve $66 | refer | The rail letter gives the delay but not its cause |
| CLM-1122 | approve $100 | refer | The receipts are dated before departure; the carrier report says 26 hours |
| CLM-1123 | approve $89 | refer | The ferry certificate gives the delay but not its cause |

Two more are shared payout misses on hard baggage claims: CLM-1011 and CLM-1118, where the model does not group a suit or a camera and lens as one item. Those are reasoning errors about the set rule, not prompt-length errors.

That is the useful finding: the short prompt's ceiling is the document text, not the policy wording. If the goal is more accuracy, the next tokens should buy a one-line summary of each document's key facts, not another copy of the policy.

## Cost: input tokens are only half the bill

The input cut does not pass straight through to cost:

| Model | Input tokens | Output tokens | Cost a pass |
|---|---|---|---|
| DeepSeek `lab_short` | 1,120 | 792 | $0.0158 |
| DeepSeek `terse_text` | 661 (-41%) | 1,071 (+35%) | $0.0196 (+25%) |
| Nemotron `lab_short` | 1,216 | 254 | $0.0453 |
| Nemotron `terse_text` | 707 (-42%) | 258 (+2%) | $0.0364 (-20%) |

On DeepSeek, the 41% prompt produced 35% more output tokens, almost all reasoning, so the pass cost rose 25%. On Nemotron, where the output stayed flat, the input cut became a 20% cheaper pass. Across both models, `terse_json` was 11% cheaper and `terse_text` 8% cheaper. A smaller prompt is not automatically a smaller bill for a reasoning model.

## What I would use

- **`terse_json`** is the safe cut: 29% fewer input tokens, the same 59/80 strict score, and 11% cheaper. One decision fewer, but no clear loss.
- **`terse_text`** is the smallest cut: 41% fewer input tokens, 58/80 (one claim behind, inside the noise), identical decision accuracy, and 8% cheaper. On DeepSeek it is exactly as accurate as the lab's prompt.
- Next, make the limits plan-specific (`Economy: 12 hours`) instead of a packed `12/6/3`, and test document summaries rather than more policy text.

## Caveats

- One run per prompt. With 40 claims, one claim is 2.5 points for a single model; in the combined 80-row table it is 1.25. A difference of one or two claims is within the noise. A second run of the finalists would settle the Nemotron tie.
- Two models, both paid. The free Muse model was rate-limited upstream when this ran, so it is only a commented-out option in the notebook.
- The held-out set contains claims that can only be settled by document contents. Every short prompt misses those, which is the main reason DeepSeek's decision score stops at 34/40.
- The terse wording is hand-written. It keeps the rules the labels test, but a rewrite can change meaning silently. Keep the full wording as the source of truth and rerun the eval after every change.
- No stretch challenges: the product, Ollama, RunPod and vLLM are untouched.

## Reproduce

Open [`week1day4_assignment.ipynb`](week1day4_assignment.ipynb) and run it top to bottom. Full rows are in the [`results/` folder on the `week1day4` branch of my fork](https://github.com/RuiFSP/undercover/tree/week1day4/community_contributions/ruifspinto/week1/day4/results), with the summary in `prompt_variants_summary.csv` and the queue/held-out split in `prompt_variants_by_source.csv`. Set `QUICK_LIMIT = 3` for a smoke run and `REPEATS = 2` for a stability check.
