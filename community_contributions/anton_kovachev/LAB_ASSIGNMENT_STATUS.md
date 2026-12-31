# Lab assignment status

## Scope and evidence

This review covers all 24 notebooks directly in this contribution folder. It
compares their assignment text and source with the corresponding course labs,
including the labs on `anton-undercover`, and checks for assignment write-ups
in this folder. Work performed elsewhere, including external dashboards,
deployments, write-ups and pull requests, may exist but is not evidenced here.

All notebook execution counts and saved outputs are cleared. No notebook cells
were run for this review, and no model calls or cloud operations were made.
Consequently, source code is not proof of a successful run or of assignment
results.

## Transfer review: `anton-undercover`

Reviewed all 32 top-level notebooks in `labs/` at `anton-undercover` commit
`05df49c07`, comparing code and Markdown cells with this contribution and,
for notebooks not present here, with the current branch's course labs.

- The 24 matching notebooks already contain the assignment-related source
  found in the target branch. Their remaining differences are contribution
  path adjustments or additional contribution work, including on-demand
  customer profiles and the Day 5 short-wording option.
- The eight labs not present in this folder have no additional assignment
  implementation to transfer from that branch.
- The target branch has an extra `DROP DATABASE undercover` cell in Week 2
  Day 3. It is not assignment work and was not copied.
- No notebook cells needed transferring. Saved outputs and execution counts
  on the target branch were not copied or treated as proof of a fresh run.

**Status:** "Core code written" means the main implementation is present in
source, not verified; "Partial" means some assignment work is present but
important parts or results are missing; "Not evidenced" means the requested
work or result was not found here. "No separate assignment" refers only to
that notebook.

## Week 1

| Notebook | Status | Assignment evidence and remaining work |
|---|---|---|
| [Day 2](./week1day2.ipynb) | Partial | Find the cheapest agent model consistently scoring at least 15/25. The notebook adds model and full/short-wording experiments and cost summaries; the agent experiment uses Luna. Repeated qualifying agent results and a cheapest qualifying model are not demonstrated. |
| [Day 4](./week1day4.ipynb) | Partial | Find shorter prompts that preserve accuracy and try more models. Source adds full/short selected-wording paths and comparisons across several models, including a free model. Accuracy preservation and token savings are not demonstrated; the local-product and GPU stretches are not evidenced here. |
| [Day 4 CPU](./week1day4cpu.ipynb) | Partial | The same prompt-shortening and model challenge applies. The notebook adds retry handling and a Gemma 3 1B local example, but no additional prompt-shortening experiment or demonstrated accuracy comparison. The product and GPU stretches are not evidenced here. |
| [Day 5 Lab 2](./week1day5_lab2.ipynb) | Partial | Inspect to-do and subagent steps, then compare models on accuracy, cost and time. The source streams agent steps and switches to DeepSeek; a comparison across models and its results are not evidenced. |

## Week 2

| Notebook | Status | Assignment evidence and remaining work |
|---|---|---|
| [Day 1](./week2day1.ipynb) | Partial | Compare the short wording with full wording using the payout tool, then vary `WRONGFUL_DECLINE` and rescore. Separate full and short agents, experiment calls and score tables are written; both payout experiments use the same Langfuse name. A changed penalty and resulting comparison are not evidenced, and no run results are saved. |
| [Day 2](./week2day2.ipynb) | Partial | Replace semantic search with a query-word lookup and add customer Markdown memory. Profile-read and verdict-note tools are present; missing profiles are generated on demand from customer notes, one file per customer ID. `read_knowledge` returns the whole JSON rather than searching query words, and `decide` still extracts `qdrant-find` results. The researcher subagent has the JSON tool, not the requested Qdrant and customer-memory tools. Comparisons and notes across repeated runs are not demonstrated. |
| [Day 3](./week2day3.ipynb) | Core code written | The approval graph records a rejection note, sends the agent back for review and includes a reject/retry example. The second-computer recovery stretch is not demonstrated. Separately, `pay` requires `approved_by` even for approvals routed directly to payment below the limit, so that path needs checking. |
| [Day 4](./week2day4.ipynb) | Partial | A `score_run` node follows the real workers and stores aggregate cost, time, payout and decision counts. It does not calculate the existing accuracy or mistake-cost scores in that node, and the stand-in graph does not use it. A Postgres checkpointer and resume call are written, but a kernel restart and recovery are not demonstrated. Its total time sums worker durations rather than elapsed wall-clock time. |
| [Day 5](./week2day5.ipynb) | Partial | The full/short wording choice is in the version configuration, `make_agent` and `propose_change`. Whether the improver finds a cheaper prompt meeting the objectives is not demonstrated. |
| [Day 5 Free](./week2day5free.ipynb) | Not evidenced | The configuration still builds the agent with full wording; the short-wording choice and the optional two-model routing stretch are not present in the notebook source. |

## Week 3

| Notebook | Status | Assignment evidence and remaining work |
|---|---|---|
| [Day 1](./week3day1.ipynb) | No separate assignment | This paid-route notebook has no assignment section. The personal discovery note and optional architecture decision record are stated in the free-route guide; neither write-up was found in this folder. |
| [Day 1 Free](./week3day1free.ipynb) | Not evidenced | The guide asks for a one-page discovery note with a baseline and targets, optionally an architecture decision record. It contains the instructions but no response; an external write-up may exist. |
| [Day 2 Lab 1](./week3day2_lab1.ipynb) | Partial | An `after_model` hook inspects a `record_decision` call and uses a model to check the payout against the claimed amount. The requested examples that slip through the checks, improvements and repeat with Luna are not evidenced. The hook's effectiveness is unverified. |
| [Day 2 Lab 1 Free](./week3day2_lab1free.ipynb) | Not evidenced | No assignment `after_model` payout check or optional guarded-versus-unguarded score, cost and time comparison was found. |
| [Day 2 Lab 2](./week3day2_lab2.ipynb) | Not evidenced | The source has the lab's existing $1,000 `pay_claim` policy, but not the requested third Cedar policy blocking `record_decision` approvals over $5,000 or a log-only test of it. |
| [Day 2 Lab 2 Free](./week3day2_lab2free.ipynb) | Not evidenced | The guide asks for a written comparison of enforcement on Render and at the Gateway, with an optional Blueprint. No response is present in the guide or found as a write-up in this folder. |
| [Day 3](./week3day3.ipynb) | Not evidenced | The lab provisions and searches customer memory, but the notebook and its contributed memory helpers do not show the assigned second kind of note with its own object key and vector metadata, or the two-claim search comparison. |
| [Day 3 Free](./week3day3free.ipynb) | Not evidenced | The guide asks for per-customer Supabase `PostgresStore`/pgvector memory, saving decisions and exposing a search tool. It contains instructions rather than an implementation or demonstrated result. |
| [Day 4 Lab 1](./week3day4_lab1.ipynb) | No separate assignment | This notebook contains Runtime setup and teardown; the evaluation assignment is in Lab 2. |
| [Day 4 Lab 2](./week3day4_lab2.ipynb) | Not evidenced | The notebook is present and includes deployment setup. A held-out evaluation on Runtime versus laptop, time/cost comparison and inspection of the session logs are not evidenced in its source or saved outputs. |
| [Day 4 Lab 2 Free](./week3day4_lab2free.ipynb) | Not evidenced | The guide asks for a Render stop/restart experiment and observations of the run lock before and after five minutes. No observations are recorded here. |
| [Day 5 Lab 1](./week3day5_lab1.ipynb) | Not evidenced | The notebook includes UnderCover/Copilot setup and memory configuration. A separate personal solution with approval limits, checkpoints, context, private memory and Runtime deployment, or its requested write-up, is not evidenced here. |
| [Day 5 Lab 1 Free](./week3day5_lab1free.ipynb) | Not evidenced | The guide asks for an equivalent personal solution using Render and Supabase on the free route. No solution or write-up is evidenced here. |
| [Day 5 Lab 2](./week3day5_lab2.ipynb) | Partial | Teardown and checks for UnderCover resources are written, including contributed customer and Copilot memory cleanup. Teardown specific to the personal assignment solution and evidence of its final checks are not present here. |

## Suggested next steps

1. Finish the source gaps: Week 2 Day 2's word-search memory, Day 4's run
   scoring, the free Day 5 wording option, and the Week 3 guardrail and Cedar
   tasks.
2. Run the relevant experiments and record accuracy, cost, timing and repeated
   results where requested; use the free route where appropriate. Model calls
   may incur charges.
3. Record the discovery, deployment and comparison observations or link to
   their existing write-ups. Week 3 AWS resources can incur charges: run the
   applicable teardown after each lab.
