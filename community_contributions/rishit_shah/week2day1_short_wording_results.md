# Week 2 Day 1: full vs concise policy wording

Four experiments on the 25 harder claims (`data/evals/harder`), one run each, with `openai/gpt-6-luna` (reasoning off):

- **Baseline**: the agent works out the payout itself, with the full wording (`policy_wording.md`, 1,369 words)
- **Baseline Short**: the same, with the concise wording (`policy_wording_short.md`, 808 words)
- **Payout tool**: the agent calls `calculate_payout`, with the full wording
- **Payout tool Short**: the same, with the concise wording

The per-claim results come from the Langfuse experiment traces. They match the run scores in the notebook.

## Scores

| | Baseline | Baseline Short | Payout tool | Payout tool Short |
|---|---|---|---|---|
| Accuracy (decision and payout within $1) | 0.48 (12/25) | 0.44 (11/25) | 0.84 (21/25) | **0.96 (24/25)** |
| Decision accuracy | 0.80 | 0.80 | 0.92 | **0.96** |
| Precision | 1.00 (9/9) | 1.00 (9/9) | 1.00 (12/12) | 1.00 (13/13) |
| Recall | 0.64 (9/14) | 0.64 (9/14) | 0.86 (12/14) | **0.93 (13/14)** |
| Kappa | 0.70 | 0.70 | 0.87 | **0.93** |
| Straight-through rate | 0.64 | 0.68 | 0.76 | 0.76 |
| Cost of mistakes | $6,190.51 | $9,250.43 | $3,156.99 | **$1,500.00** |
| LLM cost | $0.0079 | **$0.0068** | $0.0108 | $0.0103 |

Recall is measured over the 14 claims the handlers approved; precision over the claims the agent approved. The handlers' straight-through rate is 0.76.

**Precision is 1.00 in every run.** None of the agents paid a claim the handler declined or referred. All four runs matched the handlers on all 5 declines and all 6 referrals. Every mistake was on one of the 14 approvals. So precision doesn't separate these agents; recall and the cost of mistakes do.

## Individual mistakes vs the average

| | Baseline | Baseline Short | Payout tool | Payout tool Short |
|---|---|---|---|---|
| Mistakes | 13 | 14 | 4 | 1 |
| Average cost per claim (the Langfuse score) | $247.62 | $370.02 | $126.28 | $60.00 |
| Average cost per mistake | $476.19 | $660.75 | $789.25 | $1,500.00 |
| Median cost per mistake | $158.20 | $316.38 | $808.50 | $1,500.00 |
| Largest mistake | $1,500.00 | $2,160.44 | $1,500.00 | $1,500.00 |
| Share of the cost from $1,500+ mistakes | 48% | 72% | 95% | 100% |

The average cost per claim falls from $247.62 to $60.00 as the agent improves. Over the same runs, the average cost per mistake **rises** from $476.19 to $1,500.00. The payout tool removes the many small arithmetic mistakes. The few mistakes left are wrong decisions, and each of those costs the flat $1,500 of a wrongful decline. So the average per claim shows how often the agent is wrong, but it hides how expensive each remaining mistake is. With the tool, almost all of the cost comes from one or two claims.

### Every mistake

| Claim | Handler | Baseline | Baseline Short | Payout tool | Payout tool Short |
|---|---|---|---|---|---|
| CLM-1201 | approve $553.28 | refer: $50 | refer: $50 | | |
| CLM-1202 | approve $2,048.44 | $3,000.00: $951.56 | $2,800.00: $751.56 | | |
| CLM-1203 | approve $2,910.44 | refer: $50 | $750.00: $2,160.44 | $2,870.44: $40.00 | |
| CLM-1204 | approve $4,787.25 | $4,945.45: $158.20 | $5,000.00: $212.75 | | |
| CLM-1205 | approve $1,021.14 | $1,500.00: $478.86 | $950.14: $71.00 | | |
| CLM-1206 | approve $1,450.01 | $1,350.00: $100.01 | $1,249.00: $201.01 | | |
| CLM-1207 | approve $1,306.72 | $1,400.00: $93.28 | decline: $1,500 | $1,189.73: $116.99 | |
| CLM-1208 | approve $3,668.80 | $3,209.20: $459.60 | $4,088.80: $420.00 | | |
| CLM-1209 | approve $4,180.15 | decline: $1,500 | decline: $1,500 | decline: $1,500 | |
| CLM-1214 | approve $622.60 | | $800.00: $177.40 | | |
| CLM-1215 | approve $1,415.78 | refer: $50 | $1,500.00: $84.22 | | |
| CLM-1216 | approve $1,677.90 | $939.90: $738.00 | refer: $50 | | |
| CLM-1217 | approve $1,335.90 | $1,396.90: $61.00 | decline: $1,500 | | |
| CLM-1218 | approve $4,427.95 | decline: $1,500 | $5,000.00: $572.05 | decline: $1,500 | decline: $1,500 |

A blank cell is a correct answer. Each filled cell shows the agent's answer, then the cost of that mistake.

By kind of mistake:

| | Baseline | Baseline Short | Payout tool | Payout tool Short |
|---|---|---|---|---|
| Wrong amount on a correct approval | 8, $3,040.51 | 9, $4,650.43 | 2, $156.99 | 0 |
| Wrongful decline ($1,500 each) | 2, $3,000 | 3, $4,500 | 2, $3,000 | 1, $1,500 |
| Needless referral ($50 each) | 3, $150 | 2, $100 | 0 | 0 |
| Wrongful payment | 0 | 0 | 0 | 0 |

## What the results show

- **The payout tool matters more than the wording.** With either wording, the tool cuts mistakes from 13–14 to 1–4 and the cost of wrong amounts from $3,000–4,650 to under $160. The baseline's mistakes are mostly arithmetic. The tool's are judgment.
- **Without the tool, the concise wording is worse.** It is 14% cheaper in LLM cost, but the cost of mistakes rises by $3,060. It declined CLM-1217, which involved a scuba dive to 9 meters. The concise wording says scuba "below 10 meters" is an adventure sport, which is ambiguous; the full wording says "deeper than 10 meters". It also overpaid CLM-1214, where the concise wording leaves out the rule that cover continues on a delay home.
- **With the tool, the concise wording did best of all:** 0.96 accuracy, one mistake, and 5% cheaper than the full wording. It got CLM-1209 right (rafting at grade 3 is not "above grade 3"), which both full-wording runs declined.
- **CLM-1218 is the hardest claim, and no run got it right.** The storm was named after the policy was bought, so it was not publicly known at purchase. Three runs declined it as a publicly known event. Baseline Short approved it but paid the $5,000 maximum without taking off the refunds and credits.

## Caveats

- **Each experiment ran once (`N_TIMES = 1`).** The gaps between the two wordings come down to one to three claims. Single claims flipped both ways between wordings. The concise wording fixed CLM-1209 with the tool, and it broke CLM-1217 without the tool. Before choosing a wording, run each experiment several times and compare the averages.
- **The cost of mistakes depends on `WRONGFUL_DECLINE`.** With the tool, 95–100% of the cost comes from wrongful declines, so the ranking of the two tool runs depends mostly on that one number.
