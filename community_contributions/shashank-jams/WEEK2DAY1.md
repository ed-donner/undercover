# Week 2 Day 1 lab for ResumeScreener: a months tool against the model counting

ResumeScreener is my own version of UnderCover: it screens job applications against a rubric instead of deciding claims. Ed's lab compares the agent working out a payout itself with a Python payout tool. In ResumeScreener the long calculation is counting months of experience for two knock-outs: K1 (36 months of engineering) and K2 (12 months shipping AI to real users). The code is on my fork, on the [`week1day3-shashankj` branch](https://github.com/shark79/undercover/tree/week1day3-shashankj/community_contributions/shashank-jams).

## 1. What changed

- **Rubric 2026.4** says how to count: a role counts its start and end months, and "present" counts to the application date. Before this, a screener was marked against a rule the rubric never stated.
- **[`week2day1_months.py`](https://github.com/shark79/undercover/blob/week1day3-shashankj/community_contributions/shashank-jams/labs/week2day1_months.py)** has the counting rules as code, with 11 tests.
- **[`week2day1.ipynb`](https://github.com/shark79/undercover/blob/week1day3-shashankj/community_contributions/shashank-jams/labs/week2day1.ipynb)** mirrors Ed's lab: Langfuse tracing, scoring, and two experiments. Both screeners run on GPT-6 Luna at medium effort through OpenRouter.

## 2. What it needed

- **25 synthetic harder applications**, written by hand. Each resume has 6 to 8 dated roles and covers the cases that are easy to get wrong:
  - overlapping roles
  - part-time and intern roles, which count half
  - contracts and founder roles, which count in full
  - bootcamps, which count for nothing
  - dates given only as years

  Each application has a recruiter's decision (13 approve, 6 reject, 6 hold), the correct K1 and K2 months, and one tempting mistake that usually flips the decision. `check.py` validates the set.
- **The product's own scoring:** the `Screen` schema, the score worked out from the ratings, and the pilot's checks. The lab judges screens exactly as the product does.

## 3. The tool call

The months tool is `calculate_months(application_date, roles)`. The model does the labelling: it lists every dated role with its kind (full-time, contract, founder, internship, part-time or coursework), whether it was engineering, and whether it shipped AI.

The code does the counting:
- it counts every month from start to end
- it counts overlapping months once, at the highest weight
- it reads years-only dates both ways, and marks the knock-out "unclear" if the two readings disagree
- it returns pass, fail or unclear

The model still makes every judgement: ratings, holds and the decision. The baseline has the same prompt and rubric, and counts the months itself.

## 4. How we ran it in Langfuse

- The 25 applications are a Langfuse dataset, with the recruiter's answer as each item's expected output.
- `run_experiment` ran each screener over the dataset 5 times, 5 applications at a time: 250 screens, each with its own trace.
- Item evaluators score each screen:
  - **Right:** the decision, every knock-out and the score band all match, and C1 and C3 are within one point. C1 and C3 are the two critical criteria: production AI work and evaluation.
  - **Months right:** K1 and K2 are each within one month of the key, or both are unclear.
- A run evaluator scores the whole run.
- A screen that recorded nothing counts as a hold, since a recruiter would pick it up. This happened once per experiment, on a runaway screen in run 1. Both applications were holds in the key, so each counts as a correct decision. The effect is the same in both experiments.
- A 5-application trial run came first. All runs together cost about $0.45.

## 5. Results (average of 5 runs of 25; ± is one standard deviation across runs, with the lowest and highest run)

| | Baseline | Months tool |
|---|---|---|
| Months counted right | **78.4%** ± 7.8 (68 to 88) | **85.6%** ± 4.6 (80 to 92) |
| Decision matches recruiter | 94.4% ± 4.6 | 93.6% ± 3.6 |
| Whole screen right | 80.0% ± 7.5 | 80.0% ± 6.3 |
| Kappa (agreement beyond chance) | 0.909 | 0.892 |
| Precision: approvals that were right | 0.957 | 0.907 |
| Recall: good candidates approved | 0.938 | 0.985 |
| Decided without a recruiter (recruiters: 76%) | 74.4% | 77.6% |
| Wrong decisions, of 125 | 7: 3 needless holds, 3 wrongful approves, 1 wrongful reject | 8: 0 needless holds, 7 wrongful approves, 1 wrongful reject |
| Screens wrong on the decision or the months, of 125 | 32 | 22 |
| Cost of mistakes per run (reject $2,000, approve $150, hold $40) | $514 (from $0 to $2,040) | $610 (from $150 to $2,000) |
| Model cost per run (without the runaway screen) | $0.039 ($0.032) | $0.044 ($0.037) |

**What it means**

1. **The tool fixed years-only dates.** Months misses fell from 27 to 18, and two applications account for the whole gain:
   - **APP-5204:** the baseline miscounted it in 4 of 5 runs and held it over its years-only dates 3 times. The tool did neither.
   - **APP-5222:** the baseline missed it in all 5 runs. The tool got it right every time.

   Elsewhere, the tool removed 8 scattered counting misses but added 7 labelling misses.
2. **Decisions did not improve.** The two screeners made 7 and 8 wrong decisions out of 125, which is a tie, so my earlier 2-run result (4 against 1) did not hold up over 5 runs. About half of the wrong decisions come from judgement, which no calculator can fix:
   - **APP-5217:** evaluation skills appear only in the skills list, so C3 should fail.
   - **APP-5219 and APP-5210:** the reapplication rule was misread.
   - **APP-5220 (baseline):** approved once, even though the months were counted right.
3. **The tool is only as good as the labels it is given.**
   - **APP-5220:** the model counted a part-time AI role in full, so K2 came out as 30 months instead of 18, and it approved twice an application that should have been held.
   - **APP-5213:** the model's roles added up to 11 months of K2 instead of 16, which led to the tool's one $2,000 wrongful reject.
4. **Cost of mistakes and approval habits are too noisy to compare.**
   - **Cost of mistakes:** one $2,000 wrongful reject in each experiment swings a run between $0 and $2,000, so $514 against $610 means nothing yet. Without those two rejects it is $114 against $210.
   - **Approvals:** in these runs the tool screener approved more good candidates (recall 0.985) and more weak ones (precision 0.907). But 4 of its 7 wrongful approves are APP-5217 and APP-5219, which are judgement misses the baseline also made.
5. **There is an open question for the rubric owner.** In every run, both screeners leave a 3-month AI role that is still being built out of K2 (APP-5209 and APP-5215), and the answer key counts it. The rubric doesn't say whether a role still in progress has "shipped to real users". The gap never flips a decision, but settling it could change the key.

**Takeaway:** put fixed rules in code. The tool ended the years-only mistakes, and each trace shows exactly which roles went into it. But measure over enough runs, and name the applications behind each difference: two runs showed a gain in decisions that five did not confirm. The next step is to tighten how the model labels roles (part-time against contract, and what "shipped to real users" means).
